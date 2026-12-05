import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _production_settings(**overrides):
    values = {
        "ENVIRONMENT": "production",
        "DEBUG": False,
        "DATABASE_URL": "postgresql+asyncpg://app_prod:super_strong_db_pass_2026@db.prod.internal:5432/shopnojatra",
        "SECRET_KEY": "app-secret-" + "a" * 48,
        "SUPABASE_JWT_SECRET": "jwt-secret-" + "b" * 48,
        "TICKET_SIGNING_PRIVATE_KEY": "c" * 64,
        "ALLOWED_ORIGINS": ["https://shopnojatra.com"],
        "BKASH_WEBHOOK_SECRET": "bkash-secret-" + "1" * 40,
        "NAGAD_WEBHOOK_SECRET": "nagad-secret-" + "2" * 40,
        "ROCKET_WEBHOOK_SECRET": "rocket-secret-" + "3" * 40,
        "STRIPE_WEBHOOK_SECRET": "stripe-secret-" + "4" * 40,
        "CARD_WEBHOOK_SECRET": "card-secret-" + "5" * 40,
    }
    values.update(overrides)
    return values


def test_production_accepts_distinct_strong_webhook_secrets():
    settings = Settings(**_production_settings())

    assert settings.ENVIRONMENT == "production"


@pytest.mark.parametrize(
    "overrides",
    [
        {"BKASH_WEBHOOK_SECRET": "short-secret"},
        {"CARD_WEBHOOK_SECRET": "bkash-secret-" + "1" * 40},
        {"STRIPE_WEBHOOK_SECRET": "whsec_mock_stripe_webhook_secret"},
        {"SECRET_KEY": ""},
        {"SECRET_KEY": "production-quality-secret-key-shopno-jatra-travel-ecosystem"},
        {"SUPABASE_JWT_SECRET": "super-secret-jwt-token-with-at-least-32-characters"},
        {"TICKET_SIGNING_PRIVATE_KEY": None},
        {"TICKET_SIGNING_PRIVATE_KEY": "d185746f92486759278795d65a9407683ee5f8b625eeb73d035c87cd94b7cd9c"},
        {"TICKET_SIGNING_PRIVATE_KEY": "CHANGE_ME_32_byte_ed25519_private_key_hex"},
        {"DATABASE_URL": "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres"},
    ],
)
def test_production_rejects_weak_or_reused_webhook_secrets(overrides):
    with pytest.raises(ValidationError, match="SECURITY FAULT"):
        Settings(**_production_settings(**overrides))


def test_settings_repr_never_exposes_secrets():
    prod = Settings(**_production_settings())
    rendered = repr(prod)
    assert prod.SECRET_KEY not in rendered
    assert prod.SUPABASE_JWT_SECRET not in rendered
    assert prod.TICKET_SIGNING_PRIVATE_KEY not in rendered
    assert prod.DATABASE_URL not in rendered
    assert "***REDACTED***" in rendered
