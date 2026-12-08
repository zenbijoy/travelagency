# INTEGRATION_STATUS

## Working locally (mock / in-repo, no live credentials needed)
- Supabase/Postgres schema via migrations in this push (not yet run on a live DB).
- Internal booking, pricing, ledger, notification outbox (existing + Phase 0 fixes).
- Price-watch evaluation, multi-city optimisation, offline sync, document wallet, expenses, packing rules (deterministic, in-repo).

## Interface + mock only — BLOCKED_EXTERNAL_DEPENDENCY
- Flight tracking provider: MockFlightProvider only. Live provider (e.g. FlightAware) needs credentials. `GET /live-trips/provider-status` returns BLOCKED.
- Weather provider: MockWeatherProvider only; `use_forecast=true` returns forecast_status blocked_no_provider with a climate-based list.
- bKash / Nagad / SSLCommerz (+ Stripe/Rocket for verification): adapter interface + mock adapter (MOCK- references). Real adapter raises RuntimeError / GatewayVerificationBlocked. No production-ready claim.
- Bangla STT/TTS: interface + mock only; no audio is stored.
- Emergency numbers: 6 countries verified (BD, IN, NP, TH, SG, MY, 2026-12-08, sources in migration seed); all other countries blocked.

## Needs credentials / access before production use
- Staging Supabase/Postgres DB (to run migrations 20261218, 20261219 x2, 20261220 and duplicate checks).
- Payment gateway sandbox credentials in the vault (never in chat / code).
- Flight tracking + weather provider API keys.
- Bangla ASR/TTS provider account.
- FCM / notification provider keys if live push is required (existing infra was not re-verified live).

## Never claimed as connected
- No mock integration in this push is reported as production-connected.
