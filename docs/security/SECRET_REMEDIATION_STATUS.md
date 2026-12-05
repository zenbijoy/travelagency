# ShopnoJatra — Secret Hygiene & Credential Remediation Status (P0)

**Status**: `CODE REMEDIATED — OWNER ROTATION & .env.local CLEANUP REQUIRED`  
**Owners**: Cline (Backend Secret Config) & Antigravity (Root `.env*` Governance)  
**Audit Date**: 2026-12-01  

> [!CAUTION]
> **Zero Secret Values Printed**: This document records only credential *categories*, file locations, remediation status, and rotation procedures. No secret values are included.

---

## 1. Findings & Code Remediation Summary

| Item | Location | Finding | Action Taken | Status |
|---|---|---|---|---|
| **Hardcoded Ed25519 Ticket Private Key** | `backend/app/core/config.py` | Default `TICKET_SIGNING_PRIVATE_KEY` & `TICKET_SIGNING_PUBLIC_KEY` hex strings committed in source (`HEAD` / working tree). | Removed hardcoded defaults (`Optional[str] = None`); retained compromised key hex in `insecure_secrets` blocklist; added ephemeral key generation in `backend/tests/conftest.py`. | **Fixed in Code** (Rotation Required) |
| **Hardcoded App / JWT / Webhook Fallbacks** | `backend/app/core/config.py` | `SECRET_KEY`, `SUPABASE_JWT_SECRET`, and 5 payment webhook secrets (`BKASH`, `NAGAD`, `ROCKET`, `STRIPE`, `CARD`) had predictable non-empty string defaults. | Replaced defaults with `""`; preserved all legacy default strings in `insecure_secrets`; added placeholder detection (`CHANGE_ME*`, `your-*`). | **Fixed in Code** |
| **Production `DATABASE_URL` Guard** | `backend/app/core/config.py` | `validate_production_security` did not reject default `postgres:postgres@localhost` connection strings in production. | Added explicit production `DATABASE_URL` validation rejecting empty, `postgres:postgres@localhost`, and `CHANGE_ME` values. | **Fixed in Code** |
| **Secret Exposure via `__repr__` / Logs** | `backend/app/core/config.py`, `backend/app/services/surge_service.py` | `Settings` repr could expose raw attribute values if logged; `surge_service.py` allowed empty `SECRET_KEY` HMAC signing. | Overrode `Settings.__repr__`/`__str__` to emit `secrets='***REDACTED***'`; guarded empty `SECRET_KEY` in `surge_service.py`. | **Fixed in Code** |
| **Root `.env.example`** | `.env.example` | Contained `TICKET_SIGNING_PRIVATE_KEY` placeholder in the Expo client root template. | Removed `TICKET_SIGNING_PRIVATE_KEY` from root `.env.example` (kept `EXPO_PUBLIC_TICKET_PUBLIC_KEY` only) and moved backend key placeholders to `backend/.env.example`. | **Fixed** |
| **Root `.env.local`** | `.env.local` (git-ignored) | Contains `DATABASE_URL` (114 chars) alongside `EXPO_PUBLIC_SUPABASE_*` variables. | Preserved developer's local file per non-destructive policy; `.gitignore` verified (`*.env.local` ignored). Coordinated removal + DB password rotation documented below. | **Pending Owner Action** |
| **Root `.env`** | `.env` (git-ignored) | Contains `EXPO_PUBLIC_*` client configuration only (`SUPABASE_URL`, `ANON_KEY`, `FIREBASE_*`, `TICKET_PUBLIC_KEY`, `API_URL`). | Verified ignored by `.gitignore` (`.env*`) and contains no backend private keys. | **Verified Clean** |
| **Git Ignore Verification** | `.gitignore` | Must prevent `.env`, `.env.local`, `backend/.env`, `apps/*/.env.local`, `*.key`, `*.pem` from tracking. | Verified via `git ls-files .env*` (only `*.env.example` tracked) and `git check-ignore -v`. | **Verified** |

---

## 2. Exposed Credential Categories (No Values Printed)

1. **Offline E-Ticket Signing Keypair (Ed25519)** — Category: Cryptographic Private Signing Key (`TICKET_SIGNING_PRIVATE_KEY` + `TICKET_SIGNING_PUBLIC_KEY`). Previously committed as default values in `backend/app/core/config.py` and git history (`HEAD`).
2. **PostgreSQL Connection Credential** — Category: Database Superuser/Pooler URI (`DATABASE_URL`) located in local untracked `.env.local`.
3. **Symmetric JWT / App / Webhook Defaults** — Category: Known Predictable Dev Fallbacks (`SECRET_KEY`, `SUPABASE_JWT_SECRET`, `BKASH_WEBHOOK_SECRET`, `NAGAD_WEBHOOK_SECRET`, `ROCKET_WEBHOOK_SECRET`, `STRIPE_WEBHOOK_SECRET`, `CARD_WEBHOOK_SECRET`) previously defaulted in `config.py` (never production secrets unless mistakenly deployed without env overrides).

---

## 3. Rotation & Revocation Instructions (Requires Explicit Owner Approval)

> [!IMPORTANT]
> Do **not** rotate live production credentials without explicit repository owner approval and coordinated deployment window.

1. **Rotate Ed25519 Ticket Signing Keypair (`TICKET_SIGNING_PRIVATE_KEY` / `EXPO_PUBLIC_TICKET_PUBLIC_KEY`)**:
   - Generate a fresh 32-byte Ed25519 keypair in a secure secrets vault (never commit to Git):
     ```powershell
     python -c "from cryptography.hazmat.primitives.asymmetric import ed25519; from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption; k=ed25519.Ed25519PrivateKey.generate(); print('PRIV_LEN=', len(k.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()).hex())); print('PUB=', k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex())"
     ```
   - Store the new private key in the backend secret manager (`TICKET_SIGNING_PRIVATE_KEY`) and publish the new public key (`TICKET_SIGNING_PUBLIC_KEY` / `EXPO_PUBLIC_TICKET_PUBLIC_KEY`).
   - Re-issue or dual-verify any active offline tickets signed under the old public key during the transition window, then retire the old public key.
2. **Rotate Database Credentials (`DATABASE_URL` in `.env.local`)**:
   - In Supabase Dashboard -> Project Settings -> Database, reset the database password (and revoke/rotate any exposed connection pooler credentials).
   - Update `DATABASE_URL` exclusively in `backend/.env` or the deployment secret manager.
   - Remove `DATABASE_URL` from root `.env.local` with owner confirmation so frontend/Expo tooling never holds direct DB credentials.
3. **Verify Production Secret Isolation**:
   - Confirm `SECRET_KEY`, `SUPABASE_JWT_SECRET`, and all 5 payment webhook secrets (`BKASH_WEBHOOK_SECRET`, `NAGAD_WEBHOOK_SECRET`, `ROCKET_WEBHOOK_SECRET`, `STRIPE_WEBHOOK_SECRET`, `CARD_WEBHOOK_SECRET`) are ≥ 32 chars, unique per provider, and stored only in the runtime secret manager.
   - Run `gitleaks` / `git log` history scrub (BFG or `git filter-repo`) if the repository is ever made public or shared beyond trusted maintainers.
