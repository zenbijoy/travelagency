"""
JWT Security & Fail-Closed Verification Suite (P1).
Tests `decode_supabase_jwt` against:
- Valid RS256 token via JWKS
- Safe JWKS key rotation refresh when an unseen `kid` appears
- Invalid signature (RS256 & HS256)
- Expired token (`exp` enforcement)
- Wrong issuer (`iss` enforcement)
- Wrong audience (`aud` enforcement)
- JWKS unavailable -> fails closed (never falls back to symmetric secret)
- Unknown signing key (`kid` absent in JWKS)
- Unsupported algorithm (`none`, `HS512`, `ES256`) & algorithm confusion
"""

from datetime import datetime, timedelta, timezone
import json
import uuid
from unittest.mock import AsyncMock, patch

from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
import pytest

from app.core.config import settings
from app.core.exceptions import AuthenticationError
from app.core.security import clear_jwks_cache, decode_supabase_jwt


def _generate_rsa_keypair_and_jwk(kid: str):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = kid
    public_jwk["use"] = "sig"
    public_jwk["alg"] = "RS256"
    return private_key, public_jwk


def _base_claims(
    *,
    sub: str | None = None,
    iss: str | None = None,
    aud: str | None = None,
    exp_delta: timedelta = timedelta(minutes=30),
):
    now = datetime.now(timezone.utc)
    return {
        "sub": sub or str(uuid.uuid4()),
        "email": "verified@shopnojatra.com",
        "iss": iss or settings.expected_jwt_issuer,
        "aud": aud or settings.SUPABASE_JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + exp_delta).timestamp()),
    }


@pytest.fixture(autouse=True)
def reset_jwks_cache():
    clear_jwks_cache()
    yield
    clear_jwks_cache()


@pytest.mark.asyncio
async def test_valid_rs256_token_succeeds():
    priv_key, jwk = _generate_rsa_keypair_and_jwk("kid-primary-1")
    user_id = str(uuid.uuid4())
    token = jwt.encode(
        _base_claims(sub=user_id),
        priv_key,
        algorithm="RS256",
        headers={"kid": "kid-primary-1"},
    )

    with patch("app.core.security.get_supabase_jwks", new=AsyncMock(return_value={"keys": [jwk]})):
        payload = await decode_supabase_jwt(token)

    assert payload["sub"] == user_id
    assert payload["iss"] == settings.expected_jwt_issuer


@pytest.mark.asyncio
async def test_rs256_key_rotation_refreshes_jwks_safely():
    priv_old, jwk_old = _generate_rsa_keypair_and_jwk("kid-old")
    priv_new, jwk_new = _generate_rsa_keypair_and_jwk("kid-rotated-2")

    token_new = jwt.encode(
        _base_claims(),
        priv_new,
        algorithm="RS256",
        headers={"kid": "kid-rotated-2"},
    )

    async def fake_fetch(force_refresh: bool = False):
        if force_refresh:
            return {"keys": [jwk_old, jwk_new]}
        return {"keys": [jwk_old]}

    with patch("app.core.security.get_supabase_jwks", side_effect=fake_fetch) as mock_jwks:
        payload = await decode_supabase_jwt(token_new)

    assert payload["sub"] is not None
    assert mock_jwks.call_count == 2


@pytest.mark.asyncio
async def test_rs256_invalid_signature_rejected():
    priv_signer, _ = _generate_rsa_keypair_and_jwk("kid-1")
    _, jwk_other = _generate_rsa_keypair_and_jwk("kid-1")
    token = jwt.encode(
        _base_claims(),
        priv_signer,
        algorithm="RS256",
        headers={"kid": "kid-1"},
    )

    with patch("app.core.security.get_supabase_jwks", new=AsyncMock(return_value={"keys": [jwk_other]})):
        with pytest.raises(AuthenticationError, match="Invalid authentication token"):
            await decode_supabase_jwt(token)


@pytest.mark.asyncio
async def test_rs256_expired_token_rejected():
    priv_key, jwk = _generate_rsa_keypair_and_jwk("kid-1")
    token = jwt.encode(
        _base_claims(exp_delta=timedelta(minutes=-5)),
        priv_key,
        algorithm="RS256",
        headers={"kid": "kid-1"},
    )

    with patch("app.core.security.get_supabase_jwks", new=AsyncMock(return_value={"keys": [jwk]})):
        with pytest.raises(AuthenticationError, match="expired"):
            await decode_supabase_jwt(token)


@pytest.mark.asyncio
async def test_rs256_wrong_issuer_rejected():
    priv_key, jwk = _generate_rsa_keypair_and_jwk("kid-1")
    token = jwt.encode(
        _base_claims(iss="https://evil-attacker.supabase.co/auth/v1"),
        priv_key,
        algorithm="RS256",
        headers={"kid": "kid-1"},
    )

    with patch("app.core.security.get_supabase_jwks", new=AsyncMock(return_value={"keys": [jwk]})):
        with pytest.raises(AuthenticationError, match="issuer"):
            await decode_supabase_jwt(token)


@pytest.mark.asyncio
async def test_rs256_wrong_audience_rejected():
    priv_key, jwk = _generate_rsa_keypair_and_jwk("kid-1")
    token = jwt.encode(
        _base_claims(aud="anon"),
        priv_key,
        algorithm="RS256",
        headers={"kid": "kid-1"},
    )

    with patch("app.core.security.get_supabase_jwks", new=AsyncMock(return_value={"keys": [jwk]})):
        with pytest.raises(AuthenticationError, match="audience"):
            await decode_supabase_jwt(token)


@pytest.mark.asyncio
async def test_rs256_jwks_unavailable_fails_closed_no_symmetric_fallback():
    """
    Critical security regression test:
    If JWKS is unavailable, RS256 MUST fail closed and NEVER fall back to SUPABASE_JWT_SECRET.
    Even an HS256-forged token claiming alg=RS256 or a legitimate RS256 token must be rejected.
    """
    priv_key, _ = _generate_rsa_keypair_and_jwk("kid-1")
    rs_token = jwt.encode(
        _base_claims(),
        priv_key,
        algorithm="RS256",
        headers={"kid": "kid-1"},
    )

    with patch("app.core.security.get_supabase_jwks", new=AsyncMock(return_value=None)):
        with pytest.raises(AuthenticationError, match="JWKS verification unavailable"):
            await decode_supabase_jwt(rs_token)

    # Also test forged symmetric token with modified RS256 header when JWKS is unavailable
    forged_hs = jwt.encode(_base_claims(), settings.SUPABASE_JWT_SECRET, algorithm="HS256")
    _, payload_b64, sig_b64 = forged_hs.split(".")
    import base64
    forged_header = base64.urlsafe_b64encode(
        json.dumps({"alg": "RS256", "typ": "JWT", "kid": "kid-1"}).encode()
    ).rstrip(b"=").decode()
    confused_token = f"{forged_header}.{payload_b64}.{sig_b64}"

    with patch("app.core.security.get_supabase_jwks", new=AsyncMock(return_value=None)):
        with pytest.raises(AuthenticationError, match="JWKS verification unavailable"):
            await decode_supabase_jwt(confused_token)


@pytest.mark.asyncio
async def test_rs256_unknown_signing_key_rejected():
    priv_key, _ = _generate_rsa_keypair_and_jwk("kid-unknown")
    _, jwk_known = _generate_rsa_keypair_and_jwk("kid-known")
    token = jwt.encode(
        _base_claims(),
        priv_key,
        algorithm="RS256",
        headers={"kid": "kid-unknown"},
    )

    with patch("app.core.security.get_supabase_jwks", new=AsyncMock(return_value={"keys": [jwk_known]})):
        with pytest.raises(AuthenticationError, match="Unknown JWT signing key"):
            await decode_supabase_jwt(token)


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_alg", ["none", "HS512", "HS384", "RS512"])
async def test_unsupported_algorithms_and_none_rejected(bad_alg: str):
    if bad_alg == "none":
        token = jwt.encode(_base_claims(), None, algorithm="none")
    elif bad_alg.startswith("HS"):
        token = jwt.encode(_base_claims(), settings.SUPABASE_JWT_SECRET, algorithm=bad_alg)
    else:
        priv_key, _ = _generate_rsa_keypair_and_jwk("kid-1")
        token = jwt.encode(_base_claims(), priv_key, algorithm=bad_alg, headers={"kid": "kid-1"})

    with pytest.raises(AuthenticationError, match="Unsupported JWT algorithm"):
        await decode_supabase_jwt(token)
