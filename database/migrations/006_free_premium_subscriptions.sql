-- KiranAI Free & Premium Subscription System
-- Local-first migration. Safe to re-run.
BEGIN;

CREATE TABLE IF NOT EXISTS subscription_plans (
    id VARCHAR(30) PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    price_paise BIGINT NOT NULL DEFAULT 0 CHECK (price_paise >= 0),
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    billing_interval VARCHAR(20) NOT NULL DEFAULT 'month'
        CHECK (billing_interval IN ('month', 'year', 'lifetime')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS plan_entitlements (
    plan_id VARCHAR(30) PRIMARY KEY REFERENCES subscription_plans(id) ON DELETE CASCADE,
    limits JSONB NOT NULL DEFAULT '{}'::jsonb,
    features JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_id VARCHAR(30) NOT NULL REFERENCES subscription_plans(id),
    status VARCHAR(20) NOT NULL DEFAULT 'active'
        CHECK (status IN ('pending','active','past_due','cancelled','expired')),
    provider VARCHAR(30),
    provider_order_id VARCHAR(120),
    provider_subscription_id VARCHAR(120),
    started_at TIMESTAMPTZ,
    current_period_start TIMESTAMPTZ,
    current_period_end TIMESTAMPTZ,
    cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_user_subscriptions_user_status
ON user_subscriptions(user_id, status, current_period_end DESC);

CREATE UNIQUE INDEX IF NOT EXISTS uq_user_subscriptions_provider_order
ON user_subscriptions(provider_order_id) WHERE provider_order_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS payment_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subscription_id UUID REFERENCES user_subscriptions(id) ON DELETE SET NULL,
    provider VARCHAR(30) NOT NULL,
    provider_order_id VARCHAR(120),
    provider_payment_id VARCHAR(120),
    amount_paise BIGINT NOT NULL CHECK (amount_paise >= 0),
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    status VARCHAR(20) NOT NULL DEFAULT 'created'
        CHECK (status IN ('created','authorized','captured','failed','refunded')),
    provider_event_id VARCHAR(160),
    raw_event JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_payment_provider_payment
ON payment_transactions(provider, provider_payment_id)
WHERE provider_payment_id IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_payment_provider_event
ON payment_transactions(provider, provider_event_id)
WHERE provider_event_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS usage_records (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    metric VARCHAR(60) NOT NULL,
    quantity BIGINT NOT NULL DEFAULT 1 CHECK (quantity >= 0),
    period_start DATE NOT NULL DEFAULT date_trunc('month', CURRENT_DATE)::date,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_usage_user_metric_period
ON usage_records(user_id, metric, period_start);

CREATE TABLE IF NOT EXISTS subscription_audit_logs (
    id BIGSERIAL PRIMARY KEY,
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    target_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(80) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO subscription_plans
(id, name, description, price_paise, currency, billing_interval, is_active, sort_order)
VALUES
('free', 'Free', 'Core KiranAI workspace for getting started.', 0, 'INR', 'month', TRUE, 1),
('premium', 'Premium', 'Expanded document, AI and productivity limits.', 5900, 'INR', 'month', TRUE, 2)
ON CONFLICT (id) DO NOTHING;

INSERT INTO plan_entitlements (plan_id, limits, features)
VALUES
('free',
 '{"monthly_questions":100,"monthly_uploads":10,"storage_bytes":104857600,"max_documents":10,"voice_minutes":0}'::jsonb,
 '{"document_chat":true,"voice_assistant":false,"advanced_reports":false,"smart_automation":false}'::jsonb),
('premium',
 '{"monthly_questions":2000,"monthly_uploads":200,"storage_bytes":10737418240,"max_documents":500,"voice_minutes":300}'::jsonb,
 '{"document_chat":true,"voice_assistant":true,"advanced_reports":true,"smart_automation":true}'::jsonb)
ON CONFLICT (plan_id) DO NOTHING;

-- Existing users remain on Free unless they already have a valid active subscription.
INSERT INTO user_subscriptions (user_id, plan_id, status, started_at, current_period_start, current_period_end)
SELECT u.id, 'free', 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP + INTERVAL '100 years'
FROM users u
WHERE NOT EXISTS (
    SELECT 1 FROM user_subscriptions s
    WHERE s.user_id = u.id AND s.status = 'active'
);

COMMIT;
