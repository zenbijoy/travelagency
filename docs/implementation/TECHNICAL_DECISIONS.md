# TECHNICAL_DECISIONS

## Money
- Integer minor units (paisa) / Decimal everywhere for prices, taxes, fees, commission, refunds. No float for money. Client-supplied prices are never trusted; server recalculates from catalogue/quote and verifies exact amount on payment confirmation.

## Pricing / quotes
- Quotes expire (15 min, existing contract preserved). Redeem is atomic with FOR UPDATE; expired quotes return 410. No mid-transaction commit inside redeem.

## Idempotency / ledger
- Webhook and payment confirmation use claim-first idempotency (SAVEPOINT claim, duplicate/in-flight/failed distinguished). Commission/loyalty are paid only on the first confirmed transition. Ledger record_payment dedupes; Booking.idempotency_key has a UNIQUE backstop.

## Tenancy / auth
- Tenant context is resolved server-side and validated against membership; frontend-supplied tenant IDs are not trusted. RBAC uses existing permissions (e.g. bookings.view/create/edit, payments.settle). Webhook secrets are required in production (fail-closed); no insecure secret fallbacks.

## Predictions
- Price and demand forecasts are deterministic baselines (moving average / seasonal / linear trend) with confidence shown low when history is thin. No guaranteed fare-drop promises, no ML accuracy claims.

## External providers
- Every live provider (flight tracking, weather, bKash/Nagad/SSLCommerz, Bangla STT/TTS) is an adapter interface + mock. Live adapters raise a BLOCKED error without credentials. Mock data is always labelled mock/sample.

## Emergency data
- Only 6 countries seeded with source-attributed, verified numbers (2026-12-08). All other countries return verified:false instead of invented numbers.

## Merging parallel work
- Phase 0, 1a and 1b were built in parallel staging folders from the same base commit. The only overlapping files were backend/app/api/v1/router.py and backend/app/models/__init__.py; both were merged by union (75 routers, all model exports from both sides). A staging README.md that would have overwritten the repo README was excluded from the push.
