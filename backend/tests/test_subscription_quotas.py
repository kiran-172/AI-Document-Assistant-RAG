"""Focused tests for KiranAI subscription quota accounting.

These tests exercise record_usage() with a small SQL-aware fake session and
verify that upload validation failures do not reach quota accounting.

They do not replace PostgreSQL integration tests for real concurrent requests.
"""
import asyncio
import io
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from backend import subscriptions, upload


class FakeResult:
    def __init__(self, *, mapping=None, scalar=None):
        self.mapping = mapping
        self.scalar = scalar

    def mappings(self):
        return self

    def first(self):
        return self.mapping

    def scalar_one(self):
        return self.scalar

    def scalar_one_or_none(self):
        return self.scalar


class FakeUsageDB:
    def __init__(self, plan_id="free", limits=None, used=None, period_end=None):
        self.plan_id = plan_id
        self.period_end = period_end or (datetime.now(timezone.utc) + timedelta(days=10))
        self.limits = limits or {
            "monthly_uploads": 10,
            "monthly_questions": 100,
        }
        self.used = dict(used or {})
        self.inserted = []
        self.statements = []

    def execute(self, query, params=None):
        sql = " ".join(str(query).split())
        params = params or {}
        self.statements.append(sql)

        if "pg_advisory_xact_lock" in sql:
            return FakeResult()

        if "FROM user_subscriptions s" in sql:
            return FakeResult(mapping={
                "id": "subscription-id",
                "plan_id": self.plan_id,
                "status": "active",
                "current_period_end": self.period_end,
            })

        if "SELECT limits FROM plan_entitlements" in sql:
            return FakeResult(scalar=self.limits)

        if "SELECT COALESCE(SUM(quantity),0) FROM usage_records" in sql:
            return FakeResult(
                scalar=self.used.get(params["metric"], 0)
            )

        if "INSERT INTO usage_records" in sql:
            metric = params["metric"]
            quantity = params["quantity"]
            self.used[metric] = self.used.get(metric, 0) + quantity
            self.inserted.append((metric, quantity))
            return FakeResult()

        raise AssertionError(f"Unexpected SQL in quota test: {sql}")


@pytest.mark.parametrize(
    ("plan_id", "metric", "limit"),
    [
        ("free", "monthly_uploads", 10),
        ("premium", "monthly_uploads", 200),
        ("free", "monthly_questions", 100),
        ("premium", "monthly_questions", 2000),
    ],
)
def test_usage_allowed_through_plan_limit(plan_id, metric, limit):
    db = FakeUsageDB(
        plan_id=plan_id,
        limits={metric: limit},
        used={metric: limit - 1},
    )

    subscriptions.record_usage(db, "user-1", metric)

    assert db.used[metric] == limit
    assert db.inserted == [(metric, 1)]


@pytest.mark.parametrize(
    ("plan_id", "metric", "limit"),
    [
        ("free", "monthly_uploads", 10),
        ("premium", "monthly_uploads", 200),
        ("free", "monthly_questions", 100),
        ("premium", "monthly_questions", 2000),
    ],
)
def test_usage_blocked_after_plan_limit(plan_id, metric, limit):
    db = FakeUsageDB(
        plan_id=plan_id,
        limits={metric: limit},
        used={metric: limit},
    )

    with pytest.raises(HTTPException) as exc:
        subscriptions.record_usage(db, "user-1", metric)

    assert exc.value.status_code == 429
    assert db.used[metric] == limit
    assert db.inserted == []


def test_quota_check_uses_transaction_advisory_lock():
    db = FakeUsageDB(used={"monthly_questions": 0})

    subscriptions.record_usage(db, "user-1", "monthly_questions")

    lock_index = next(
        i for i, sql in enumerate(db.statements)
        if "pg_advisory_xact_lock" in sql
    )
    usage_read_index = next(
        i for i, sql in enumerate(db.statements)
        if "SELECT COALESCE(SUM(quantity),0) FROM usage_records" in sql
    )
    assert lock_index < usage_read_index


def test_invalid_pdf_does_not_reach_quota_accounting(monkeypatch, tmp_path):
    monkeypatch.setattr(upload, "UPLOAD_DIR", tmp_path)

    def unexpected_db():
        pytest.fail("Database/quota accounting must not run for an invalid PDF.")

    monkeypatch.setattr(upload, "SessionLocal", unexpected_db)
    monkeypatch.setattr(
        upload,
        "record_usage",
        lambda *args, **kwargs: pytest.fail(
            "Invalid PDF must not consume an upload quota."
        ),
    )

    file = UploadFile(
        file=io.BytesIO(b"not-a-pdf"),
        filename="invalid.pdf",
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            upload.upload_document(
                file=file,
                current_user={"id": "user-1"},
            )
        )

    assert exc.value.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_expired_premium_subscription_uses_free_quota():
    db = FakeUsageDB(
        plan_id="premium",
        limits={"monthly_uploads": 10},
        used={"monthly_uploads": 10},
        period_end=datetime.now(timezone.utc) - timedelta(seconds=1),
    )

    with pytest.raises(HTTPException) as exc:
        subscriptions.record_usage(db, "user-1", "monthly_uploads")

    assert exc.value.status_code == 429
    assert db.inserted == []
