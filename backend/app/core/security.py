"""
Security, Supabase JWT Authentication & HMAC-SHA256 Webhook Verification.
Enforces Zero-Trust token validation and cryptographic signature verification across gateways.
"""

import hashlib
import hmac
import logging
import time
from typing import Any, Dict, Optional
import httpx
import jwt
from jwt.exceptions import (
    ExpiredSignatureError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidTokenError,
    MissingRequiredClaimError,
    PyJWTError,
)

from app.core.config import settings
from app.core.exceptions import AuthenticationError

logger = logging.getLogger(__name__)

# Cached JWKS keys for RS256 verification with bounded TTL
_jwks_cache: Optional[Dict[str, Any]] = None
_jwks_cache_fetched_at: float = 0.0
_JWKS_CACHE_TTL_SECONDS: float = 300.0
_ALLOWED_JWT_ALGORITHMS = {"HS256", "RS256", "ES256"}


def clear_jwks_cache() -> None:
    """Clear cached JWKS keys (used during key rotation or tests)."""
    global _jwks_cache, _jwks_cache_fetched_at
    _jwks_cache = None
    _jwks_cache_fetched_at = 0.0


def _resolve_jwks_url() -> Optional[str]:
    if settings.SUPABASE_JWKS_URL:
        return settings.SUPABASE_JWKS_URL
    if settings.ENVIRONMENT.lower() == "testing":
        return None
    if settings.SUPABASE_URL:
        return f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
    return None


async def get_supabase_jwks(force_refresh: bool = False) -> Optional[Dict[str, Any]]:
    """Fetch and cache JWKS public keys from Supabase with TTL and rotation refresh."""
    global _jwks_cache, _jwks_cache_fetched_at

    now = time.monotonic()
    if (
        not force_refresh
        and _jwks_cache is not None
        and (now - _jwks_cache_fetched_at) < _JWKS_CACHE_TTL_SECONDS
    ):
        return _jwks_cache

    jwks_url = _resolve_jwks_url()
    if not jwks_url:
        return None

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(jwks_url)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict) and isinstance(data.get("keys"), list):
                    _jwks_cache = data
                    _jwks_cache_fetched_at = time.monotonic()
                    return _jwks_cache
                logger.warning("Supabase JWKS response missing valid 'keys' array")
            else:
                logger.warning(f"Supabase JWKS fetch returned HTTP {resp.status_code}")
    except Exception as exc:
        logger.warning(f"Failed to fetch Supabase JWKS from {jwks_url}: {exc}")
    return None


async def decode_supabase_jwt(token: str) -> Dict[str, Any]:
    """
    Validate and decode a Supabase Auth JWT with Zero-Trust fail-closed semantics:
    - RS256 MUST verify strictly via Supabase JWKS (fails closed if JWKS unavailable).
    - HS256 verifies strictly via SUPABASE_JWT_SECRET (never mixed with RS256).
    - Enforces issuer, audience, expiry (`exp`), and subject (`sub`) claims.
    - Supports safe JWKS key rotation by refreshing once when an unseen `kid` arrives.
    """
    if not token or not isinstance(token, str):
        raise AuthenticationError("Missing or malformed Authorization token")

    token = token.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()

    if not token:
        raise AuthenticationError("Missing or malformed Authorization token")

    expected_issuer = settings.expected_jwt_issuer
    expected_audience = settings.SUPABASE_JWT_AUDIENCE
    decode_options = {
        "require": ["exp", "sub", "iss", "aud"],
        "verify_signature": True,
        "verify_exp": True,
        "verify_iss": True,
        "verify_aud": True,
    }

    try:
        unverified_header = jwt.get_unverified_header(token)
        alg = unverified_header.get("alg")

        if not alg or alg not in _ALLOWED_JWT_ALGORITHMS:
            raise AuthenticationError(f"Unsupported JWT algorithm: {alg}")

        if alg == "HS256":
            if not settings.SUPABASE_JWT_SECRET:
                raise AuthenticationError("HS256 verification secret is not configured")
            payload = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                issuer=expected_issuer,
                audience=expected_audience,
                options=decode_options,
            )
        elif alg in ("RS256", "ES256"):
            kid = unverified_header.get("kid")
            if not kid or not isinstance(kid, str):
                raise AuthenticationError(f"{alg} token missing required 'kid' header")

            jwks = await get_supabase_jwks(force_refresh=False)
            if not jwks or not jwks.get("keys"):
                raise AuthenticationError(f"{alg} JWKS verification unavailable")

            key_dict = next((k for k in jwks["keys"] if k.get("kid") == kid), None)
            if key_dict is None:
                # Attempt single cache refresh to handle safe Supabase key rotation
                refreshed_jwks = await get_supabase_jwks(force_refresh=True)
                if not refreshed_jwks or not refreshed_jwks.get("keys"):
                    raise AuthenticationError(f"{alg} JWKS verification unavailable")
                key_dict = next((k for k in refreshed_jwks["keys"] if k.get("kid") == kid), None)

            if key_dict is None:
                raise AuthenticationError(f"Unknown JWT signing key ('kid': {kid})")

            if alg == "RS256":
                if key_dict.get("kty") and key_dict.get("kty") != "RSA":
                    raise AuthenticationError("Invalid JWK key type for RS256 verification")
                public_key = jwt.algorithms.RSAAlgorithm.from_jwk(key_dict)
            else:
                if key_dict.get("kty") and key_dict.get("kty") != "EC":
                    raise AuthenticationError("Invalid JWK key type for ES256 verification")
                public_key = jwt.algorithms.ECAlgorithm.from_jwk(key_dict)

            payload = jwt.decode(
                token,
                public_key,
                algorithms=[alg],
                issuer=expected_issuer,
                audience=expected_audience,
                options=decode_options,
            )
        else:
            raise AuthenticationError(f"Unsupported JWT algorithm: {alg}")

        if not payload.get("sub"):
            raise AuthenticationError("JWT token missing 'sub' subject claim")

        return payload

    except AuthenticationError:
        raise
    except ExpiredSignatureError:
        raise AuthenticationError("Authentication token has expired")
    except InvalidIssuerError:
        raise AuthenticationError("Invalid JWT issuer")
    except InvalidAudienceError:
        raise AuthenticationError("Invalid JWT audience")
    except MissingRequiredClaimError as exc:
        raise AuthenticationError(f"JWT missing required claim: {exc.claim}")
    except (InvalidTokenError, PyJWTError) as exc:
        logger.warning(f"Supabase JWT validation failed: {exc}")
        raise AuthenticationError(f"Invalid authentication token: {str(exc)}")


def verify_hmac_sha256(raw_payload: bytes, signature: Optional[str], secret: str) -> bool:
    """
    Constant-time HMAC-SHA256 signature verification to prevent timing attacks.
    """
    if not signature or not secret:
        return False
    try:
        clean_sig = signature.strip().lower()
        if clean_sig.startswith("sha256="):
            clean_sig = clean_sig[7:].strip()
        expected = hmac.new(secret.encode("utf-8"), raw_payload, hashlib.sha256).hexdigest().lower()
        return hmac.compare_digest(expected, clean_sig)
    except Exception as exc:
        logger.error(f"Error computing HMAC-SHA256 signature: {exc}")
        return False


def verify_bkash_webhook_signature(
    raw_payload: bytes,
    signature: Optional[str],
    secret: Optional[str] = None,
) -> bool:
    """Validate bKash webhook callback signature using HMAC-SHA256."""
    webhook_secret = secret or settings.BKASH_WEBHOOK_SECRET
    return verify_hmac_sha256(raw_payload, signature, webhook_secret)


def verify_nagad_webhook_signature(
    raw_payload: bytes,
    signature: Optional[str],
    secret: Optional[str] = None,
) -> bool:
    """Validate Nagad payment callback signature using HMAC-SHA256."""
    webhook_secret = secret or settings.NAGAD_WEBHOOK_SECRET
    return verify_hmac_sha256(raw_payload, signature, webhook_secret)


def verify_rocket_webhook_signature(
    raw_payload: bytes,
    signature: Optional[str],
    secret: Optional[str] = None,
) -> bool:
    """Validate DBBL Rocket webhook callback signature using HMAC-SHA256."""
    webhook_secret = secret or settings.ROCKET_WEBHOOK_SECRET
    return verify_hmac_sha256(raw_payload, signature, webhook_secret)


def verify_stripe_webhook_signature(
    raw_payload: bytes,
    signature: Optional[str],
    secret: Optional[str] = None,
) -> bool:
    """
    Validate Stripe webhook signature header (t=timestamp,v1=signature) or raw HMAC-SHA256.
    """
    if not signature:
        return False
    webhook_secret = secret or settings.STRIPE_WEBHOOK_SECRET
    if not webhook_secret:
        return False

    # Check if standard Stripe header format: t=xxx,v1=xxx
    if "t=" in signature and "v1=" in signature:
        parts = dict(item.strip().split("=", 1) for item in signature.split(",") if "=" in item)
        t = parts.get("t")
        v1 = parts.get("v1")
        if not t or not v1:
            return False
        signed_payload = f"{t}.".encode("utf-8") + raw_payload
        return verify_hmac_sha256(signed_payload, v1, webhook_secret)

    return verify_hmac_sha256(raw_payload, signature, webhook_secret)


def verify_card_webhook_signature(
    raw_payload: bytes,
    signature: Optional[str],
    secret: Optional[str] = None,
) -> bool:
    """Validate generic Card / SSLCommerz payment callback signature using HMAC-SHA256."""
    webhook_secret = secret or settings.CARD_WEBHOOK_SECRET
    return verify_hmac_sha256(raw_payload, signature, webhook_secret)
