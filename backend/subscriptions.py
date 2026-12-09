import base64
import hashlib
import hmac
import json
import logging
import os
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from backend.auth import get_current_user, require_admin
from backend.database import SessionLocal

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])
logger = logging.getLogger(__name__)


def _razorpay_credentials():
    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    if not key_id or not key_secret:
        raise HTTPException(status_code=503, detail="Razorpay test credentials are not configured.")
    return key_id, key_secret


def _as_dict(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (ValueError, TypeError):
            return {}
    return {}


def _current_subscription(db, user_id):
    return db.execute(text("""
        SELECT s.id, s.plan_id, s.status, s.current_period_start,
               s.current_period_end, s.cancel_at_period_end,
               p.name AS plan_name, p.price_paise, p.currency, p.billing_interval
        FROM user_subscriptions s
        JOIN subscription_plans p ON p.id = s.plan_id
        WHERE s.user_id = CAST(:uid AS UUID)
          AND s.status IN ('active','past_due','cancelled')
        ORDER BY CASE WHEN s.status = 'active' THEN 0 ELSE 1 END,
                 s.current_period_end DESC NULLS LAST
        LIMIT 1
    """), {"uid": str(user_id)}).mappings().first()


@router.get("/plans")
def list_plans():
    db = SessionLocal()
    try:
        rows = db.execute(text("""
            SELECT p.id, p.name, p.description, p.price_paise, p.currency,
                   p.billing_interval, e.limits, e.features
            FROM subscription_plans p
            LEFT JOIN plan_entitlements e ON e.plan_id = p.id
            WHERE p.is_active = TRUE
            ORDER BY p.sort_order, p.price_paise
        """)).mappings().all()
        return {"plans": [
            {"id": r["id"], "name": r["name"], "description": r["description"],
             "price_paise": r["price_paise"], "currency": r["currency"],
             "billing_interval": r["billing_interval"],
             "limits": _as_dict(r["limits"]), "features": _as_dict(r["features"])}
            for r in rows
        ]}
    finally:
        db.close()


@router.get("/me")
def my_subscription(user=Depends(get_current_user)):
    db = SessionLocal()
    try:
        sub = _current_subscription(db, user["id"])
        if not sub:
            raise HTTPException(status_code=404, detail="Subscription record not found.")
        entitlement = db.execute(text("""
            SELECT limits, features FROM plan_entitlements WHERE plan_id = :plan
        """), {"plan": sub["plan_id"]}).mappings().first()
        return {
            "subscription": {
                "id": str(sub["id"]), "plan_id": sub["plan_id"],
                "plan_name": sub["plan_name"], "status": sub["status"],
                "price_paise": sub["price_paise"], "currency": sub["currency"],
                "billing_interval": sub["billing_interval"],
                "current_period_start": sub["current_period_start"],
                "current_period_end": sub["current_period_end"],
                "cancel_at_period_end": sub["cancel_at_period_end"]
            },
            "limits": _as_dict(entitlement["limits"]) if entitlement else {},
            "features": _as_dict(entitlement["features"]) if entitlement else {}
        }
    finally:
        db.close()


@router.get("/usage")
def my_usage(user=Depends(get_current_user)):
    db = SessionLocal()
    try:
        rows = db.execute(text("""
            SELECT metric, SUM(quantity)::bigint AS used
            FROM usage_records
            WHERE user_id = CAST(:uid AS UUID)
              AND period_start = date_trunc('month', CURRENT_DATE)::date
            GROUP BY metric
        """), {"uid": str(user["id"])}).mappings().all()
        return {"period": date.today().replace(day=1).isoformat(),
                "usage": {r["metric"]: r["used"] for r in rows}}
    finally:
        db.close()


@router.post("/checkout")
def create_checkout(user=Depends(get_current_user)):
    key_id, key_secret = _razorpay_credentials()
    db = SessionLocal()
    try:
        plan = db.execute(text("""
            SELECT id, name, price_paise, currency, billing_interval
            FROM subscription_plans WHERE id = 'premium' AND is_active = TRUE
        """)).mappings().first()
        if not plan or plan["price_paise"] <= 0:
            raise HTTPException(status_code=400, detail="Premium plan is not available.")
        existing = _current_subscription(db, user["id"])
        if existing and existing["plan_id"] == "premium" and existing["status"] == "active":
            raise HTTPException(status_code=409, detail="You already have an active Premium subscription.")

        payload = json.dumps({
            "amount": int(plan["price_paise"]),
            "currency": plan["currency"],
            "receipt": f"kiranai_{str(user['id'])[:8]}_{int(datetime.now(timezone.utc).timestamp())}",
            "notes": {"user_id": str(user["id"]), "plan_id": "premium"}
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.razorpay.com/v1/orders", data=payload,
            headers={"Content-Type": "application/json",
                     "Authorization": "Basic " + base64.b64encode(f"{key_id}:{key_secret}".encode()).decode()},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                order = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # Log only safe, allow-listed Razorpay error fields; never log request headers or credentials.
            error_details = {}
            try:
                error_payload = json.loads(exc.read().decode("utf-8"))
                error = error_payload.get("error", {}) if isinstance(error_payload, dict) else {}
                if isinstance(error, dict):
                    for field in ("code", "description", "field", "source", "step", "reason"):
                        value = error.get(field)
                        if isinstance(value, (str, int, float)):
                            error_details[field] = str(value)[:300]
            except (ValueError, UnicodeDecodeError):
                pass
            logger.error(
                "Razorpay order creation failed: http_status=%s razorpay_error=%s",
                exc.code,
                error_details or "No safe error details returned",
            )
            raise HTTPException(status_code=502, detail="Unable to create payment order with Razorpay.") from exc
        except urllib.error.URLError as exc:
            reason = exc.reason
            reason_type = type(reason).__name__
            logger.error("Razorpay order creation connection error: reason_type=%s", reason_type)
            raise HTTPException(status_code=502, detail="Unable to create payment order with Razorpay.") from exc
        except TimeoutError as exc:
            logger.error("Razorpay order creation timed out.")
            raise HTTPException(status_code=502, detail="Unable to create payment order with Razorpay.") from exc

        db.execute(text("""
            INSERT INTO payment_transactions
            (user_id, provider, provider_order_id, amount_paise, currency, status)
            VALUES (CAST(:uid AS UUID), 'razorpay', :order_id, :amount, :currency, 'created')
        """), {"uid": str(user["id"]), "order_id": order["id"],
               "amount": plan["price_paise"], "currency": plan["currency"]})
        db.commit()
        return {"key_id": key_id, "order_id": order["id"],
                "amount": order["amount"], "currency": order["currency"],
                "name": "KiranAI Premium", "description": "Premium monthly subscription",
                "prefill": {"email": user["email"], "name": user.get("full_name") or ""}}
    except HTTPException:
        db.rollback()
        raise
    finally:
        db.close()


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str = Field(min_length=5, max_length=120)
    razorpay_payment_id: str = Field(min_length=5, max_length=120)
    razorpay_signature: str = Field(min_length=20, max_length=256)


@router.post("/verify-payment")
def verify_payment(payload: VerifyPaymentRequest, user=Depends(get_current_user)):
    _, key_secret = _razorpay_credentials()
    expected = hmac.new(
        key_secret.encode(),
        f"{payload.razorpay_order_id}|{payload.razorpay_payment_id}".encode(),
        hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, payload.razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment signature verification failed.")

    db = SessionLocal()
    try:
        payment = db.execute(text("""
            SELECT id, amount_paise, currency, status, provider_payment_id
            FROM payment_transactions
            WHERE provider = 'razorpay' AND provider_order_id = :order_id
              AND user_id = CAST(:uid AS UUID)
            FOR UPDATE
        """), {"order_id": payload.razorpay_order_id, "uid": str(user["id"])}).mappings().first()
        if not payment:
            raise HTTPException(status_code=404, detail="Payment order not found for this account.")
        if payment["status"] == "captured":
            saved_payment_id = str(payment["provider_payment_id"] or "")
            if saved_payment_id == payload.razorpay_payment_id:
                return {"success": True, "message": "Payment was already applied."}
            raise HTTPException(
                status_code=409,
                detail="This order was already captured with a different payment ID. Please contact support."
            )

        # Verify captured status and amount directly with Razorpay before granting access.
        req = urllib.request.Request(
            f"https://api.razorpay.com/v1/payments/{payload.razorpay_payment_id}",
            headers={"Authorization": "Basic " + base64.b64encode(f"{os.getenv('RAZORPAY_KEY_ID')}:{key_secret}".encode()).decode()}
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                remote = json.loads(response.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            raise HTTPException(status_code=502, detail="Could not verify payment status with Razorpay.") from exc

        if (remote.get("order_id") != payload.razorpay_order_id or
            remote.get("status") != "captured" or
            int(remote.get("amount", -1)) != int(payment["amount_paise"]) or
            str(remote.get("currency", "")).upper() != str(payment["currency"]).upper()):
            raise HTTPException(status_code=400, detail="Payment is not captured or amount does not match.")

        used_payment = db.execute(text("""
            SELECT id FROM payment_transactions
            WHERE provider = 'razorpay' AND provider_payment_id = :payment_id
              AND id <> :payment_row_id
            FOR UPDATE
        """), {"payment_id": payload.razorpay_payment_id,
               "payment_row_id": payment["id"]}).first()
        if used_payment:
            raise HTTPException(status_code=409, detail="This payment is already linked to another transaction.")
        now = datetime.now(timezone.utc)
        end = now + timedelta(days=30)
        sub_id = db.execute(text("""
            INSERT INTO user_subscriptions
            (user_id, plan_id, status, provider, provider_order_id,
             started_at, current_period_start, current_period_end)
            VALUES (CAST(:uid AS UUID), 'premium', 'active', 'razorpay', :order_id,
                    :now, :now, :end)
            RETURNING id
        """), {"uid": str(user["id"]), "order_id": payload.razorpay_order_id,
               "now": now, "end": end}).scalar_one()
        db.execute(text("""
            UPDATE user_subscriptions SET status = 'expired', updated_at = CURRENT_TIMESTAMP
            WHERE user_id = CAST(:uid AS UUID) AND id <> :sid AND status = 'active'
        """), {"uid": str(user["id"]), "sid": sub_id})
        db.execute(text("""
            UPDATE payment_transactions
            SET provider_payment_id = :payment_id, status = 'captured',
                subscription_id = :sid, updated_at = CURRENT_TIMESTAMP
            WHERE id = :id
        """), {"payment_id": payload.razorpay_payment_id, "sid": sub_id, "id": payment["id"]})
        db.execute(text("""
            UPDATE users SET subscription_plan = 'premium', subscription_status = 'active'
            WHERE id = CAST(:uid AS UUID)
        """), {"uid": str(user["id"])})
        db.execute(text("""
            INSERT INTO subscription_audit_logs(actor_user_id, target_user_id, action, details)
            VALUES (CAST(:uid AS UUID), CAST(:uid AS UUID), 'premium_activated',
                    jsonb_build_object('provider_order_id', :order_id, 'payment_id', :payment_id))
        """), {"uid": str(user["id"]), "order_id": payload.razorpay_order_id,
               "payment_id": payload.razorpay_payment_id})
        db.commit()
        return {"success": True, "message": "Premium activated successfully.",
                "subscription_id": str(sub_id), "current_period_end": end.isoformat()}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@router.post("/webhook")
async def razorpay_webhook(request: Request, x_razorpay_signature: str = Header(default="")):
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="Razorpay webhook secret is not configured.")

    body = await request.body()
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not x_razorpay_signature or not hmac.compare_digest(expected, x_razorpay_signature):
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")

    try:
        event = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Invalid webhook payload.")

    event_id = request.headers.get("x-razorpay-event-id", "").strip()
    if not event_id:
        raise HTTPException(status_code=400, detail="Missing Razorpay event ID.")

    event_type = str(event.get("event", "unknown"))
    db = SessionLocal()
    try:
        # Unique(provider, provider_event_id) prevents duplicate delivery records.
        inserted = db.execute(text("""
            INSERT INTO subscription_webhook_events
                (provider, provider_event_id, event_type, payload, processing_status)
            VALUES
                ('razorpay', :event_id, :event_type, CAST(:payload AS JSONB), 'received')
            ON CONFLICT (provider, provider_event_id) DO NOTHING
            RETURNING id
        """), {
            "event_id": event_id,
            "event_type": event_type,
            "payload": json.dumps(event),
        }).scalar_one_or_none()

        if inserted is None:
            db.commit()
            return {"received": True, "duplicate": True}

        db.execute(text("""
            INSERT INTO subscription_audit_logs(action, details)
            VALUES (
                'razorpay_webhook_received',
                jsonb_build_object('event_id', :event_id, 'event', :event_type)
            )
        """), {"event_id": event_id, "event_type": event_type})

        # Payment activation remains exclusively in authenticated verify-payment.
        db.commit()
        return {"received": True, "duplicate": False}

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


class AdminPlanUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=1000)
    price_paise: int = Field(ge=0, le=100000000)
    is_active: bool = True
    limits: dict[str, int] = {}
    features: dict[str, bool] = {}


@router.put("/admin/plans/{plan_id}")
def admin_update_plan(plan_id: str, payload: AdminPlanUpdate,
                      admin=Depends(require_admin)):
    if plan_id not in ("free", "premium"):
        raise HTTPException(status_code=404, detail="Plan not found.")
    db = SessionLocal()
    try:
        exists = db.execute(text("SELECT id FROM subscription_plans WHERE id = :id"),
                            {"id": plan_id}).first()
        if not exists:
            raise HTTPException(status_code=404, detail="Plan not found.")
        db.execute(text("""
            UPDATE subscription_plans
            SET name=:name, description=:description, price_paise=:price,
                is_active=:active, updated_at=CURRENT_TIMESTAMP
            WHERE id=:id
        """), {"name": payload.name, "description": payload.description,
               "price": payload.price_paise, "active": payload.is_active, "id": plan_id})
        db.execute(text("""
            UPDATE plan_entitlements
            SET limits=CAST(:limits AS JSONB), features=CAST(:features AS JSONB),
                updated_at=CURRENT_TIMESTAMP
            WHERE plan_id=:id
        """), {"limits": json.dumps(payload.limits), "features": json.dumps(payload.features),
               "id": plan_id})
        db.execute(text("""
            INSERT INTO subscription_audit_logs(actor_user_id, action, details)
            VALUES (CAST(:admin AS UUID), 'plan_updated',
                    jsonb_build_object('plan_id', :plan, 'price_paise', :price))
        """), {"admin": str(admin["id"]), "plan": plan_id, "price": payload.price_paise})
        db.commit()
        return {"success": True, "message": "Plan updated."}
    except HTTPException:
        db.rollback()
        raise
    finally:
        db.close()


@router.get("/admin/overview")
def admin_subscription_overview(admin=Depends(require_admin)):
    db = SessionLocal()
    try:
        totals = db.execute(text("""
            SELECT
              (SELECT COUNT(*) FROM user_subscriptions WHERE plan_id='premium' AND status='active') AS active_premium,
              (SELECT COUNT(*) FROM payment_transactions WHERE status='captured') AS successful_payments,
              (SELECT COALESCE(SUM(amount_paise),0) FROM payment_transactions WHERE status='captured') AS revenue_paise,
              (SELECT COUNT(*) FROM payment_transactions WHERE status='failed') AS failed_payments
        """)).mappings().one()
        return {"success": True, **dict(totals)}
    finally:
        db.close()


def record_usage(db, user_id: str, metric: str, quantity: int = 1):
    """Call from protected feature routes before performing billable work."""
    if quantity < 1:
        raise ValueError("quantity must be positive")
    # Serialize quota checks for this user/metric until the surrounding
    # transaction commits or rolls back. This prevents concurrent requests
    # from both passing the same remaining allowance.
    lock_key = f"kiranai-usage:{user_id}:{metric}"
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
        {"lock_key": lock_key},
    )

    sub = _current_subscription(db, user_id)

    # Premium access is valid only while the subscription is active and its
    # billing period has not ended. A missing end date must not grant Premium.
    period_end = sub.get("current_period_end") if sub else None
    premium_is_current = (
        sub is not None
        and sub["status"] == "active"
        and period_end is not None
        and period_end > datetime.now(timezone.utc)
    )
    plan_id = sub["plan_id"] if premium_is_current else "free"
    ent = db.execute(text("SELECT limits FROM plan_entitlements WHERE plan_id=:plan"),
                     {"plan": plan_id}).scalar_one_or_none()
    if ent is None:
        raise HTTPException(
            status_code=503,
            detail="Subscription limits are not configured. Please contact support.",
        )
    limits = _as_dict(ent)
    if metric not in limits:
        raise HTTPException(
            status_code=503,
            detail=f"The {metric} limit is not configured for this plan.",
        )
    limit = limits[metric]
    used = db.execute(text("""
        SELECT COALESCE(SUM(quantity),0) FROM usage_records
        WHERE user_id=CAST(:uid AS UUID) AND metric=:metric
          AND period_start=date_trunc('month', CURRENT_DATE)::date
    """), {"uid": user_id, "metric": metric}).scalar_one()
    if limit is not None and int(used) + quantity > int(limit):
        raise HTTPException(status_code=429, detail=f"{metric} plan limit reached. Upgrade your plan for more usage.")
    db.execute(text("""
        INSERT INTO usage_records(user_id, metric, quantity)
        VALUES (CAST(:uid AS UUID), :metric, :quantity)
    """), {"uid": user_id, "metric": metric, "quantity": quantity})
