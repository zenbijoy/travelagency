"""
Application Configuration & Parameterized Enterprise Settings.
Uses Pydantic v2 Settings for type-safe environment configuration with zero hardcoded business logic.
"""

from pathlib import Path
from typing import List, Optional
import warnings
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_TOURISM_RESEARCH_DIR = _REPO_ROOT / "storage" / "tourism_research"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application Identity & Environment
    APP_NAME: str = "Shopno Jatra API"
    COMPANY_NAME: str = "Shopno Jatra (স্বপ্ন যাত্রা)"
    SERVICE_ROLE: str = "api"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = ""
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:8081",
        "http://localhost:19006",
    ]

    # Localization, Support & Corporate Information
    DEFAULT_CURRENCY: str = "BDT"
    DEFAULT_COUNTRY: str = "Bangladesh"
    SUPPORT_HELPLINE: str = "+880 9612-000000"
    SUPPORT_EMAIL: str = "support@shopnojatra.com"
    VERIFICATION_URL_BASE: str = "https://shopnojatra.com/verify"

    # Financial & Business Parameters (No Hardcoded Numbers)
    AGENCY_COMMISSION_PERCENTAGE: float = 5.0
    VAT_TAX_PERCENTAGE: float = 5.0
    MINIMUM_PAYOUT_THRESHOLD_PAISA: int = 50000
    BOOKING_SERVICE_FEE: float = 50.0
    LOYALTY_POINTS_PER_CURRENCY_SPENT: float = 0.1  # 1 point per 10 BDT
    LOYALTY_TIER_SILVER_THRESHOLD: float = 1000.0
    LOYALTY_TIER_GOLD_THRESHOLD: float = 5000.0
    LOYALTY_TIER_DIAMOND_THRESHOLD: float = 15000.0
    SEAT_LOCK_TTL_SECONDS: int = 600  # 10 minutes lock hold window

    # Supabase PostgreSQL (asyncpg pool)
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres"
    DATABASE_REPLICA_URLS: List[str] = []
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    DB_ECHO: bool = False

    # Supabase Authentication & JWT
    SUPABASE_URL: str = "https://htkpmrfhoijznigwimwj.supabase.co"
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_JWT_ALGORITHM: str = "HS256"
    SUPABASE_JWKS_URL: Optional[str] = None
    SUPABASE_JWT_ISSUER: Optional[str] = None
    SUPABASE_JWT_AUDIENCE: str = "authenticated"

    @property
    def expected_jwt_issuer(self) -> str:
        if self.SUPABASE_JWT_ISSUER:
            return self.SUPABASE_JWT_ISSUER.rstrip("/")
        return f"{self.SUPABASE_URL.rstrip('/')}/auth/v1"

    # Redis Cache & Rate Limiting
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_CACHE_TTL_SECONDS: int = 300  # 5 minutes TTL
    REDIS_MAX_CONNECTIONS: int = 50
    RATE_LIMIT_DEFAULT: str = "100/minute"
    RATE_LIMIT_SEARCH: str = "60/minute"
    RATE_LIMIT_AI: str = "20/minute"

    # L1 In-Memory Cache & Two-Tier Architecture
    L1_CACHE_MAX_SIZE: int = 10000
    L1_CACHE_TTL_SECONDS: int = 60
    CACHE_L1_HOT_TTL_SECONDS: int = 15  # 15s TTL for hot travel routes (DAC->CXB, DAC->SYL)
    CACHE_L2_TTL_SECONDS: int = 900  # 15 mins (flight catalogs, hotel amenities, tour lists)
    CACHE_COMPRESSION_THRESHOLD_BYTES: int = 1024  # 1KB threshold for Brotli/Gzip
    HOT_FLIGHT_ROUTES: List[str] = ["DAC-CXB", "DAC-SYL", "DAC-CGP", "CXB-DAC", "SYL-DAC", "CGP-DAC"]
    HOT_HOTEL_CITIES: List[str] = ["Cox's Bazar", "Coxs Bazar", "Sylhet", "Dhaka", "Chittagong", "Kuakata"]
    EDGE_CACHE_CONTROL_HEADER: str = "public, max-age=60, s-maxage=300, stale-while-revalidate=86400, stale-if-error=3600"

    # Circuit Breakers
    CIRCUIT_BREAKER_FAILURE_THRESHOLD: int = 5
    CIRCUIT_BREAKER_RECOVERY_SECONDS: float = 20.0

    # Security & Nonce Windows
    NONCE_EXPIRY_SECONDS: int = 300  # 5 minutes
    NONCE_MIN_LENGTH: int = 16

    # Celery Task Queue
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"
    CELERY_TASK_TIME_LIMIT: int = 300

    # Encrypted PostgreSQL backups stored in a dedicated Cloudflare R2 prefix.
    BACKUP_ENCRYPTION_KEY: Optional[str] = None
    BACKUP_R2_PREFIX: str = "admin-backups"
    BACKUP_RETENTION_DAYS: int = 30
    BACKUP_TASK_TIME_LIMIT_SECONDS: int = 7200
    PG_DUMP_BINARY: str = "pg_dump"

    # Google Gemini AI
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.8-flash"

    # Ed25519 Ticket Cryptographic Signing (Offline-Capable E-Tickets)
    # Must be provided explicitly via environment/secrets manager (no hardcoded key fallback).
    TICKET_SIGNING_PRIVATE_KEY: Optional[str] = None
    TICKET_SIGNING_PUBLIC_KEY: Optional[str] = None

    # Cloudflare R2 Storage (S3-Compatible)
    R2_ACCOUNT_ID: str = ""
    R2_ACCESS_KEY_ID: str = ""
    R2_SECRET_ACCESS_KEY: str = ""
    R2_BUCKET_NAME: str = "travel-app"
    R2_PUBLIC_DOMAIN: str = "cdn.shopnojatra.com"
    R2_PRESIGNED_URL_EXPIRES_IN: int = 3600
    MAX_UPLOAD_SIZE_BYTES: int = 5 * 1024 * 1024  # 5 MB
    ALLOWED_UPLOAD_MIME_TYPES: List[str] = [
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/jpg",
    ]

    # KYC Document Verification Settings
    KYC_MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB
    KYC_PRESIGNED_URL_EXPIRES_IN: int = 300  # 5 minutes
    KYC_ALLOWED_MIME_TYPES: List[str] = [
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/jpg",
    ]
    KYC_AGENCY_NAME_SIMILARITY_THRESHOLD: float = 0.70
    KYC_EXPIRY_WARNING_DAYS: int = 30

    @property
    def r2_endpoint_url(self) -> str:
        if self.R2_ACCOUNT_ID:
            return f"https://{self.R2_ACCOUNT_ID}.r2.cloudflarestorage.com"
        return "https://r2.cloudflarestorage.com"

    # Payment Gateways & HMAC Webhook Secrets
    BKASH_APP_KEY: str = ""
    BKASH_APP_SECRET: str = ""
    BKASH_USERNAME: str = ""
    BKASH_PASSWORD: str = ""
    BKASH_WEBHOOK_SECRET: str = ""
    BKASH_BASE_URL: str = "https://tokenized.sandbox.bka.sh/v1.2.0-beta"

    NAGAD_MERCHANT_ID: str = ""
    NAGAD_PUBLIC_KEY: str = ""
    NAGAD_PRIVATE_KEY: str = ""
    NAGAD_WEBHOOK_SECRET: str = ""

    ROCKET_MERCHANT_ID: str = ""
    ROCKET_WEBHOOK_SECRET: str = ""

    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""

    CARD_WEBHOOK_SECRET: str = ""

    # Transactional Communications (SMTP & SMS)
    SMTP_HOST: str = "smtp.sendgrid.net"
    SMTP_PORT: int = 587
    SMTP_USER: str = "apikey"
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "no-reply@shopnojatra.com"
    SMTP_FROM_NAME: str = "Shopno Jatra Travel"

    SMS_GATEWAY_URL: str = "https://api.sms-provider.com/send"
    SMS_GATEWAY_API_KEY: str = ""
    SMS_SENDER_ID: str = "ShopnoJatra"

    # Flight GDS Providers (Amadeus & Travelport)
    AMADEUS_CLIENT_ID: str = ""
    AMADEUS_CLIENT_SECRET: str = ""
    AMADEUS_API_ENV: str = "test"  # test or production
    AMADEUS_BASE_URL: str = "https://test.api.amadeus.com"
    TRAVELPORT_TARGET_BRANCH: str = ""
    TRAVELPORT_USERNAME: str = ""
    TRAVELPORT_PASSWORD: str = ""

    # Telecom Gateways (Grameenphone & Banglalink API)
    GP_SMS_API_URL: str = "https://gpcmp.grameenphone.com/ecmapigw/webresources/ecmapigw.v2"
    GP_SMS_USERNAME: str = ""
    GP_SMS_PASSWORD: str = ""
    GP_SMS_SENDER_ID: str = "8801700000000"

    BANGLALINK_SMS_API_URL: str = "https://vas.banglalink.net/sendSMS"
    BANGLALINK_SMS_USER: str = ""
    BANGLALINK_SMS_PASSWORD: str = ""
    BANGLALINK_SMS_SID: str = "ShopnoJatra"

    # Push Notification Gateway (Firebase Cloud Messaging)
    FIREBASE_PROJECT_ID: str = "swapnojatra-c04a0"
    FIREBASE_SERVER_KEY: str = ""
    FIREBASE_CREDENTIALS_JSON: str = ""

    # Free Open-Source Microservices for Tour Recommendation Engine
    QDRANT_URL: str = ""
    QDRANT_COLLECTION: str = "shopno_tours_v1"
    MEILISEARCH_URL: str = ""
    MEILISEARCH_API_KEY: str = ""
    MEILISEARCH_INDEX: str = "tours_catalog"
    RECOMMENDER_MICROSERVICE_URL: str = ""
    RECOMMENDER_TIMEOUT_SECONDS: float = 1.5
    ENABLE_LIVE_ENRICHMENT: bool = True
    OPEN_METEO_BASE_URL: str = "https://api.open-meteo.com/v1/forecast"
    OPEN_METEO_MARINE_URL: str = "https://marine-api.open-meteo.com/v1/marine"
    PHOTON_GEOCODER_URL: str = "https://photon.komoot.io/api/"
    NAGER_HOLIDAY_URL: str = "https://date.nager.at/api/v3/PublicHolidays"

    # Production Observability & Automatic SuperAdmin Crash Alerting (100% Free OSS)
    ENABLE_AUTO_SUPERADMIN_ALERTS: bool = True
    INCIDENT_ALERT_COOLDOWN_SECONDS: int = 300
    SUPERADMIN_ALERT_EMAILS: List[str] = []
    SUPERADMIN_WEBHOOK_URL: str = ""  # Free Discord/Slack/Telegram/Custom webhook
    NTFY_TOPIC_URL: str = ""  # Free ntfy.sh or self-hosted ntfy push alert URL
    ALERTMANAGER_WEBHOOK_SECRET: str = ""
    UPTIME_KUMA_WEBHOOK_SECRET: str = ""
    PROMETHEUS_URL: str = ""
    GRAFANA_URL: str = ""
    UPTIME_KUMA_URL: str = ""

    # Bangladesh Tourism Image Intelligence System (Isolated Research DB & APIs)
    RESEARCH_IMAGE_DATABASE_URL: str = (
        f"sqlite+aiosqlite:///{(_DEFAULT_TOURISM_RESEARCH_DIR / 'tourism_images_research.db').as_posix()}"
    )
    TOURISM_RESEARCH_STORAGE_DIR: str = str(_DEFAULT_TOURISM_RESEARCH_DIR)
    TOURISM_IMAGE_R2_PREFIX: str = "tourism-images"
    TOURISM_IMAGE_MIN_WIDTH: int = 800
    TOURISM_IMAGE_MIN_HEIGHT: int = 500
    TOURISM_IMAGE_HIGH_RES_WIDTH: int = 1200
    TOURISM_IMAGE_HIGH_RES_HEIGHT: int = 800
    PEXELS_API_KEY: str = ""
    PIXABAY_API_KEY: str = ""
    UNSPLASH_ACCESS_KEY: str = ""
    FLICKR_API_KEY: str = ""
    OPENVERSE_CLIENT_ID: str = ""
    OPENVERSE_CLIENT_SECRET: str = ""
    WIKIMEDIA_USER_AGENT: str = "ShopnoJatraTourismImageIntel/1.0 (https://shopnojatra.com; tech@shopnojatra.com)"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, v):
        if isinstance(v, str) and v.startswith("postgresql://"):
            return v.replace("postgresql://", "postgresql+asyncpg://", 1)
        return v

    @field_validator("DATABASE_REPLICA_URLS", mode="before")
    @classmethod
    def assemble_replica_urls(cls, v):
        if not v:
            return []
        if isinstance(v, str):
            urls = [u.strip() for u in v.split(",") if u.strip()]
            return [cls.normalize_database_url(u) for u in urls]
        elif isinstance(v, list):
            return [cls.normalize_database_url(u) for u in v]
        return v

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v):
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, (list, str)):
            return v
        raise ValueError(v)

    @staticmethod
    def _is_placeholder(value: Optional[str]) -> bool:
        if not value:
            return False
        lower = value.strip().lower()
        return lower.startswith(("change_me", "your-", "<your-", "placeholder"))

    def __repr__(self) -> str:
        return (
            f"Settings(APP_NAME={self.APP_NAME!r}, "
            f"ENVIRONMENT={self.ENVIRONMENT!r}, "
            f"DEBUG={self.DEBUG!r}, "
            "secrets='***REDACTED***')"
        )

    def __str__(self) -> str:
        return self.__repr__()

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        """
        Enforce strict production zero-trust security checks:
        Prevents starting in production or non-debug environments with default / predictable secrets.
        """
        env_lower = self.ENVIRONMENT.lower()
        is_production = env_lower == "production" or (not self.DEBUG and env_lower not in ("development", "dev", "test", "testing"))

        insecure_secrets = {
            "production-quality-secret-key-shopno-jatra-travel-ecosystem",
            "insecure-secret-key-change-in-production-1234567890",
            "super-secret-jwt-token-with-at-least-32-characters",
            "bkash-secure-webhook-hmac-secret-key",
            "nagad-secure-webhook-hmac-secret-key",
            "rocket-secure-webhook-hmac-secret-key",
            "whsec_mock_stripe_webhook_secret",
            "card-secure-webhook-hmac-secret-key",
            "d185746f92486759278795d65a9407683ee5f8b625eeb73d035c87cd94b7cd9c",
            "70b511e90e27ee772c128f9f22a8e5bfe0510b898718a5c955d0976c42d9c2b6",
        }
        insecure_database_urls = {
            "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres",
            "postgresql://postgres:postgres@localhost:5432/postgres",
        }

        if is_production and self.SERVICE_ROLE == "api":
            violations = []

            db_url = (self.DATABASE_URL or "").strip()
            if (
                not db_url
                or db_url in insecure_database_urls
                or "postgres:postgres@localhost" in db_url
                or "CHANGE_ME" in db_url
            ):
                violations.append("DATABASE_URL must be configured with non-default production database credentials.")

            if (
                not self.SECRET_KEY
                or self.SECRET_KEY in insecure_secrets
                or self._is_placeholder(self.SECRET_KEY)
                or len(self.SECRET_KEY) < 32
            ):
                violations.append("SECRET_KEY must be a unique, cryptographically strong key of at least 32 characters in production.")

            if (
                not self.SUPABASE_JWT_SECRET
                or self.SUPABASE_JWT_SECRET in insecure_secrets
                or self._is_placeholder(self.SUPABASE_JWT_SECRET)
                or len(self.SUPABASE_JWT_SECRET) < 32
            ):
                violations.append("SUPABASE_JWT_SECRET must not use predictable default values in production.")

            signing_key = (self.TICKET_SIGNING_PRIVATE_KEY or "").strip()
            if (
                not signing_key
                or signing_key in insecure_secrets
                or self._is_placeholder(signing_key)
                or len(signing_key) < 32
            ):
                violations.append("TICKET_SIGNING_PRIVATE_KEY must be configured with a unique, cryptographically secure Ed25519 private key in production.")

            webhook_secrets = [
                ("BKASH_WEBHOOK_SECRET", self.BKASH_WEBHOOK_SECRET),
                ("NAGAD_WEBHOOK_SECRET", self.NAGAD_WEBHOOK_SECRET),
                ("ROCKET_WEBHOOK_SECRET", self.ROCKET_WEBHOOK_SECRET),
                ("STRIPE_WEBHOOK_SECRET", self.STRIPE_WEBHOOK_SECRET),
                ("CARD_WEBHOOK_SECRET", self.CARD_WEBHOOK_SECRET),
            ]
            configured_webhook_secrets = []
            for name, secret in webhook_secrets:
                normalized_secret = (secret or "").strip()
                # Phase 0: a missing webhook secret was silently skipped
                # before, so production could start with webhooks that
                # can never verify (fail-closed per call, but invisible
                # until the first real payment). All five providers have
                # live webhook endpoints, so all five secrets are required.
                if not normalized_secret:
                    violations.append(
                        f"{name} must be configured in production: the "
                        f"{name} webhook endpoint is live and cannot "
                        "verify callbacks without it."
                    )
                    continue
                if (
                    len(normalized_secret) < 32
                    or normalized_secret in insecure_secrets
                    or self._is_placeholder(normalized_secret)
                ):
                    violations.append(
                        f"{name} must be a private HMAC secret of at least 32 characters in production."
                    )
                elif normalized_secret:
                    configured_webhook_secrets.append((name, normalized_secret))

            seen_webhook_secrets = set()
            for name, secret in configured_webhook_secrets:
                if secret in seen_webhook_secrets:
                    violations.append(
                        f"{name} must use a distinct secret from the other payment providers."
                    )
                seen_webhook_secrets.add(secret)

            if "*" in self.ALLOWED_ORIGINS:
                violations.append("ALLOWED_ORIGINS cannot contain wildcard '*' in production.")

            if violations:
                msg = "\n".join(f"  - {v}" for v in violations)
                raise ValueError(
                    f"\n[SECURITY FAULT] Server refused to start due to insecure configuration:\n{msg}\n"
                    "Please configure real secrets in your environment or secrets manager."
                )
        elif self.ENVIRONMENT.lower() != "testing":
            if (
                not self.SECRET_KEY
                or not self.SUPABASE_JWT_SECRET
                or not self.TICKET_SIGNING_PRIVATE_KEY
                or self.SECRET_KEY in insecure_secrets
                or self.SUPABASE_JWT_SECRET in insecure_secrets
                or self.TICKET_SIGNING_PRIVATE_KEY in insecure_secrets
            ):
                warnings.warn(
                    "SECURITY NOTICE: Backend running in development mode without full explicit secrets. "
                    "Ensure production environment variables are provided before deploying.",
                    UserWarning,
                    stacklevel=2,
                )

        return self


settings = Settings()
