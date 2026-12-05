# ShopnoJatra — Secure Booking Quote Contract Status

- **Phase**: 0 — P1 Security Hardening
- **Owners**:
  - Backend Quote & Payment Contract (`Cline`): `backend/` & `supabase/migrations/`
  - API Client & Public Web Alignment (`Copilot`): `packages/api-client/` & `apps/web-public/`
- **Date**: 2026-12-01
- **Status**: **IMPLEMENTED & BACKEND INTEGRATION TESTED — PUBLIC CHECKOUT REMAINS DISABLED**

---

## 1. Contract Architecture Summary

The insecure client-priced booking flow (`BookingItemCreate.unit_price: float` and non-persisted `/api/v1/bookings/public-quote`) has been replaced with an authoritative, atomic quote-to-booking contract backed by `booking_quotes` and exact integer-paisa arithmetic (`Decimal` with `ROUND_HALF_UP`).

| Requirement | Implementation | Source File(s) |
|---|---|---|
| 1. Server-side quote generation | `POST /api/v1/bookings/quotes` + `GET /api/v1/bookings/quotes/{quote_id}` (`BookingService.create_quote`, `get_quote`) | [bookings.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/api/v1/endpoints/bookings.py#L31-L71), [booking_service.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/services/booking_service.py#L133-L312) |
| 2. Trusted inventory verification | Live catalog lookup verifying active hotels/available rooms (`HotelRoom`), positive `Flight.available_seats`, and valid `Itinerary` budget | [booking_service.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/services/booking_service.py#L155-L260) |
| 3. Server-side price calculation | Exact integer paisa calculation (`unit_price_paisa`, `subtotal_paisa`, `tax_paisa`, `service_fee_paisa`, `total_paisa`) via `Decimal` / `ROUND_HALF_UP` | [booking.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/models/booking.py), [booking_service.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/services/booking_service.py#L62-L99) |
| 4. Quote expiration | Persisted `expires_at` (15-minute TTL); returns HTTP `410` (`QUOTE_EXPIRED`) upon expiry | [booking_service.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/services/booking_service.py#L362-L386) |
| 5. Quote ownership & tenant binding | Enforces `quote.user_id == user_id` and rejects cross-tenant mismatch (`403`) | [booking_service.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/services/booking_service.py#L354-L359) |
| 6. Atomic quote redemption | `SELECT ... FROM booking_quotes FOR UPDATE` locks row, rejects redeemed quotes (`409`), transitions quote to `redeemed` and binds `Booking.quote_id` (`UNIQUE`) | [booking_service.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/services/booking_service.py#L345-L370), [20261207_booking_quotes_contract.sql](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/supabase/migrations/20261207_booking_quotes_contract.sql) |
| 7. Idempotent booking creation | Evaluates `(user_id, idempotency_key)` **before** locking or mutating inventory; returns existing `BookingResponse` | [booking_service.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/services/booking_service.py#L334-L343) |
| 8. Inventory revalidation | Re-locks `HotelRoom` or `Flight` row with `FOR UPDATE` on redemption and re-checks availability/dates/seats before creating booking | [booking_service.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/services/booking_service.py#L389-L430) |
| 9. Payment initiation integration | `PaymentService.initiate_payment` enforces `booking.user_id == user_id` (`403`), requires `BookingStatus.PENDING_PAYMENT`, and uses authoritative `booking.final_price` + `booking.currency` | [payment_service.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/services/payment_service.py#L94-L105) |
| 10. Verified webhook confirmation | HMAC-SHA256 verified webhooks (`POST /api/v1/payments/webhook/bkash` etc.) atomically transition `payment_pending -> confirmed` | [payments.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/api/v1/endpoints/payments.py#L60-L89), [payment_service.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/services/payment_service.py#L139-L265) |

---

## 2. Client Price Removal & API Client Alignment

- `BookingItemCreate.unit_price` in [booking.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/app/schemas/booking.py#L31-L42) and [types.ts](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/packages/api-client/src/types.ts#L262-L270) is optional/deprecated and ignored by HTTP `POST /api/v1/bookings`.
- HTTP `POST /api/v1/bookings` requires `request.quote_id` (`400 Bad Request` if omitted).
- `@shopnojatra/api-client` exposes typed `bookings.createQuote` (`POST /api/v1/bookings/quotes`) and `bookings.getQuoteById` (`GET /api/v1/bookings/quotes/{quote_id}`), and `PaymentInitiateResponse` / `BookingResponse.status` match backend `PaymentResponse` and `BookingStatus`.
- [BookingModal.tsx](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/apps/web-public/src/components/BookingModal.tsx) fetches quotes via `customApiClient.bookings.createQuote`, includes `quote_id` without `unit_price`, and keeps public checkout submission disabled unless `NEXT_PUBLIC_ENABLE_QUOTE_CHECKOUT === 'true'`.

---

## 3. Targeted Integration Verification Evidence

Command executed:
`backend\.venv\Scripts\python.exe -m pytest backend/tests/test_booking_quote_contract.py backend/tests/test_booking_concurrency.py backend/tests/test_tenant_isolation.py backend/tests/test_marketplace.py backend/tests/test_ledger_service.py -v`

Result: **32 passed, 0 failed, 54 warnings** in 48.51s.

Covered assertions in [test_booking_quote_contract.py](file:///c:/Users/24030/OneDrive/Desktop/trevelagency/backend/tests/test_booking_quote_contract.py):
- Unauthenticated `POST /api/v1/bookings/quotes` rejected (`401`); nonexistent product rejected (`404`).
- 2-night hotel quote computes exact integer paisa (`subtotal_paisa`, `tax_paisa` with `ROUND_HALF_UP`, `service_fee_paisa`, `total_paisa`).
- Booking creation without `quote_id` rejected (`400`); client `unit_price: 1.0` tampering ignored.
- Cross-user quote GET/redeem rejected (`403`); expired quote rejected (`410 QUOTE_EXPIRED`).
- Duplicate `idempotency_key` returns existing booking (`201`, identical booking ID); quote replay rejected (`409`).
- Exhausted flight seats between quote and redemption rejected (`409`).
- Cross-user `POST /api/v1/payments/initiate` rejected (`403`); tampered `amount: 1.0` overridden by `booking.final_price`.
- Invalid bKash webhook HMAC rejected (`401`); valid HMAC webhook transitions booking to `confirmed`.
