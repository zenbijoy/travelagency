# ShopnoJatra — JWT Security Verification (P1)

**Status**: `VERIFIED — PASS`  
**Owner**: Cline (Backend Security Lead) & Antigravity (CTO Review)  
**Target Module**: `backend/app/core/security.py` (`decode_supabase_jwt`, `get_supabase_jwks`)  
**Configuration**: `backend/app/core/config.py` (`SUPABASE_JWKS_URL`, `SUPABASE_JWT_ISSUER`, `SUPABASE_JWT_AUDIENCE`)  
**Test Suite**: `backend/tests/test_jwt_security.py`, `backend/tests/test_auth_rbac.py`

---

## 1. Security Vulnerabilities Remediated

| Vulnerability | Previous Behaviour (`security.py`) | Hardened Behaviour |
|---|---|---|
| **RS256 Fail-Open Symmetric Fallback** | When `get_supabase_jwks()` returned `None`, `decode_supabase_jwt` fell back to `jwt.decode(token, settings.SUPABASE_JWT_SECRET, algorithms=["RS256", "HS256"])`. | **Fail Closed**: RS256 tokens strictly require a valid RSA JWK from JWKS. When JWKS is unavailable or empty, raises `AuthenticationError("RS256 JWKS verification unavailable")` (HTTP 401). |
| **Algorithm Confusion** | `algorithms=["RS256", "HS256"]` mixed asymmetric and symmetric verification paths. | Strict separation: `alg == "RS256"` allows only `algorithms=["RS256"]` with RSA JWK (`kty == "RSA"`); `alg == "HS256"` allows only `algorithms=["HS256"]` with non-empty `SUPABASE_JWT_SECRET`. All other algorithms (`none`, `HS384`, `HS512`, `RS512`, etc.) raise `AuthenticationError`. |
| **Unmatched `kid` Fallback** | `next((k for k in jwks["keys"] if k.get("kid") == kid), jwks["keys"][0])` silently fell back to `keys[0]` if `kid` was missing or unknown. | Requires non-empty `kid` header on RS256 tokens. On `kid` cache miss, performs a single `force_refresh=True` JWKS fetch for safe key rotation; if still absent, fails closed with `AuthenticationError("Unknown JWT signing key")`. |
| **Missing Audience & Issuer Verification** | `options={"verify_aud": False}` skipped `aud` and `iss` verification. | Enforces `require: ["exp", "sub", "iss", "aud"]`, `verify_exp: True`, `verify_iss: True` (`expected_jwt_issuer`), and `verify_aud: True` (`SUPABASE_JWT_AUDIENCE`, default `"authenticated"`). |
| **Stale JWKS Cache on Key Rotation** | `_jwks_cache` had no TTL and no refresh mechanism. | Added bounded 300s cache TTL (`_JWKS_CACHE_TTL_SECONDS`) + on-demand refresh on unseen `kid` + `clear_jwks_cache()`. |

---

## 2. Executed Verification Cases

Command:
```powershell
backend/.venv/Scripts/python.exe -m pytest backend/tests/test_jwt_security.py backend/tests/test_auth_rbac.py -v
```
Result: **16 passed, 0 failed** (`12` in `test_jwt_security.py`, `4` in `test_auth_rbac.py`):
- `test_valid_rs256_token_succeeds` — PASSED
- `test_rs256_key_rotation_refreshes_jwks_safely` — PASSED
- `test_rs256_invalid_signature_rejected` — PASSED
- `test_rs256_expired_token_rejected` — PASSED
- `test_rs256_wrong_issuer_rejected` — PASSED
- `test_rs256_wrong_audience_rejected` — PASSED
- `test_rs256_jwks_unavailable_fails_closed_no_symmetric_fallback` — PASSED (tested both RS256 token and HS256-forged header confusion attack)
- `test_rs256_unknown_signing_key_rejected` — PASSED
- `test_unsupported_algorithms_and_none_rejected` (`none`, `HS512`, `HS384`, `RS512`) — PASSED
- `test_auth_me_unauthorized`, `test_auth_me_valid_jwt`, `test_auth_admin_role_resolution`, `test_auth_inspect_claims` — PASSED
