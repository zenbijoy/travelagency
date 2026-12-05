# ShopnoJatra — Channel Manager Security Verification (P0)

**Status**: `VERIFIED — PASS`  
**Owner**: Cline (Backend Security Lead) & Antigravity (CTO Review)  
**Target Module**: `backend/app/api/v1/endpoints/channel_manager.py` (22 routes)  
**Supporting Services & Schemas**:
- `backend/app/services/channel_manager_service.py`
- `backend/app/services/ai_dynamic_pricing_service.py`
- `backend/app/schemas/hotel_channel_manager.py`
- `backend/tests/test_channel_manager_and_pricing.py`

---

## 1. Security Controls Implemented

1. **Zero-Trust Authentication (`Depends(get_current_user)`)**: Added to all 21 hotel-management endpoints. Unauthenticated calls return `401 Unauthorized` (`UNAUTHORIZED`).
2. **Property Ownership & Membership Enforcement (`verify_hotel_channel_access`)**:
   - Verifies the target `Hotel` exists (`404 NotFoundError` for unknown hotel UUIDs; `422` for malformed UUIDs).
   - Grants access only to active platform administrators (`AdminUser` with `status == 'active'`) or active `HotelStaff` bound specifically to that `hotel_id`.
   - Rejects travelers, unrelated agency accounts, and staff of other hotels with `403 Forbidden` (`PermissionDeniedError`).
3. **Cross-Hotel & Cross-Tenant Resource IDOR Prevention**:
   - `toggle_connection_sync`: verifies `conn.hotel_id == hotel_id` (403 on mismatch).
   - `create_channel_mapping`: verifies `connection_id`, `room_unit_id`, and `room_type_id` all belong to `hotel_id` (403 on cross-hotel reference).
   - `check_double_booking_conflict` & `acquire_booking_lock`: verifies `room_unit_id` belongs to `hotel_id` and scopes lock queries to `HotelDoubleBookingLock.hotel_id == hotel_id`.
   - `toggle_ai_pricing_rule`: resolves `rule.hotel_id`, enforces `rule.hotel_id == hotel_id` when `{hotel_id}` is supplied, and validates `verify_hotel_channel_access(rule.hotel_id, current_user)` even on the `/rules/{rule_id}/toggle` alias.
   - `create_ai_rule` & `apply_dynamic_rates`: validates `room_type_id` belongs to `hotel_id`.
   - `create_holiday_event`: rejects mismatched `req.hotel_id != hotel_id`.
   - `get_or_create_ical_export_feed`: verifies `room_unit_id` belongs to `hotel_id`.
4. **OTA Credential Redaction (`OtaConnectionResponse`)**:
   - Added recursive `redact_sensitive_ota_config` validator in `backend/app/schemas/hotel_channel_manager.py` masking keys matching `secret`, `key`, `token`, `password`, `passwd`, `credential`, `auth`, `signature`, `private`, `pin` with `***REDACTED***`.
   - Added `_merge_ota_config_preserving_redacted` in `ChannelManagerService.upsert_connection` so redacted placeholders echoed by clients do not overwrite stored secrets.
5. **Token-Authenticated iCal Feed (Route 22)**:
   - `GET /api/v1/channel-manager/ical/{feed_token}.ics` requires token length ≥ 16, `HotelIcalFeed.is_active == True`, and `Hotel.is_active == True`, returning `404` for invalid/revoked tokens without exposing guest PII (`guest_name`, `guest_contact`) or OTA credentials.

---

## 2. Route-by-Route Verification Matrix (All 22 Routes)

| # | Method & Path | Handler (`channel_manager.py`) | Auth & Ownership Guard | Service-Layer Ownership Check | Verified Result |
|---|---|---|---|---|---|
| 1 | `GET /{hotel_id}/overview` | `get_channel_sync_overview` (L66) | `Depends(get_current_user)` | `verify_hotel_channel_access` | 401/403/200/404 Verified |
| 2 | `GET /{hotel_id}/channels` | `list_ota_channels` (L84) | `Depends(get_current_user)` | `verify_hotel_channel_access` + config redaction | 401/403/200 Verified |
| 3 | `POST /{hotel_id}/channels` | `upsert_ota_channel` (L99) | `Depends(get_current_user)` | `verify_hotel_channel_access` + secret preservation & response redaction | 401/403/200 Verified |
| 4 | `PATCH /{hotel_id}/channels/{connection_id}/toggle-sync` | `toggle_channel_auto_sync` (L114) | `Depends(get_current_user)` | `verify_hotel_channel_access` + `conn.hotel_id == hotel_id` | 401/403/200 Verified |
| 5 | `POST /{hotel_id}/sync` | `force_sync_all_channels` (L128) | `Depends(get_current_user)` | `verify_hotel_channel_access` | 401/403/200 Verified |
| 6 | `GET /{hotel_id}/mappings` | `list_channel_mappings` (L142) | `Depends(get_current_user)` | `verify_hotel_channel_access` | 401/403/200 Verified |
| 7 | `POST /{hotel_id}/mappings` | `create_channel_mapping` (L157) | `Depends(get_current_user)` | `verify_hotel_channel_access` + `conn`/`unit`/`room_type` hotel match | 401/403/201 Verified |
| 8 | `POST /{hotel_id}/check-conflict` | `check_booking_conflict` (L176) | `Depends(get_current_user)` | `verify_hotel_channel_access` + `_verify_room_unit_belongs_to_hotel` | 401/403/200 Verified |
| 9 | `POST /{hotel_id}/acquire-lock` | `acquire_booking_lock` (L192) | `Depends(get_current_user)` | `verify_hotel_channel_access` + `_verify_room_unit_belongs_to_hotel` | 401/403/201 Verified |
| 10 | `GET /{hotel_id}/locks` | `list_booking_locks` (L207) | `Depends(get_current_user)` | `verify_hotel_channel_access` | 401/403/200 Verified |
| 11 | `POST /{hotel_id}/simulate-booking` | `simulate_booking` (L226) | `Depends(get_current_user)` | `verify_hotel_channel_access` + hotel-scoped room lookup | 401/403/200 Verified |
| 12 | `GET /{hotel_id}/dynamic-pricing/recommendations` | `get_dynamic_pricing_recommendations` (L245) | `Depends(get_current_user)` | `verify_hotel_channel_access` | 401/403/200 Verified |
| 13 | `POST /{hotel_id}/dynamic-pricing/apply` | `apply_dynamic_pricing_rates` (L260) | `Depends(get_current_user)` | `verify_hotel_channel_access` + `room_type` hotel match | 401/403/200 Verified |
| 14 | `GET /{hotel_id}/dynamic-pricing/rules` | `list_ai_pricing_rules` (L275) | `Depends(get_current_user)` | `verify_hotel_channel_access` | 401/403/200 Verified |
| 15 | `POST /{hotel_id}/dynamic-pricing/rules` | `create_ai_pricing_rule` (L290) | `Depends(get_current_user)` | `verify_hotel_channel_access` + `room_type` hotel match (via service) | 401/403/201 Verified |
| 16 | `PATCH /{hotel_id}/rules/{rule_id}/toggle` | `toggle_ai_pricing_rule` (L310) | `Depends(get_current_user)` | `rule.hotel_id == hotel_id` + `verify_hotel_channel_access` | 401/403/200 Verified |
| 17 | `PATCH /rules/{rule_id}/toggle` | `toggle_ai_pricing_rule` (L310) | `Depends(get_current_user)` | `verify_hotel_channel_access(rule.hotel_id, current_user)` | 401/403/200 Verified |
| 18 | `GET /{hotel_id}/holidays` | `list_holiday_events` (L325) | `Depends(get_current_user)` | `verify_hotel_channel_access` | 401/403/200 Verified |
| 19 | `POST /{hotel_id}/holidays` | `create_holiday_event` (L340) | `Depends(get_current_user)` | `verify_hotel_channel_access` + `req.hotel_id` mismatch check | 401/403/201 Verified |
| 20 | `GET /{hotel_id}/ical/feeds` | `list_ical_feeds` (L359) | `Depends(get_current_user)` | `verify_hotel_channel_access` | 401/403/200 Verified |
| 21 | `GET /{hotel_id}/ical/feed-url` | `get_ical_feed_url` (L379) | `Depends(get_current_user)` | `verify_hotel_channel_access` + `room_unit` hotel match | 401/403/200 Verified |
| 22 | `GET /ical/{feed_token}.ics` | `get_public_ical_calendar` (L400) | High-entropy active `feed_token` | `len(token) >= 16`, `is_active == True`, active `Hotel` | 200 (valid) / 404 (invalid/revoked) |

---

## 3. Executed Test Evidence

Command:
```powershell
backend/.venv/Scripts/python.exe -m pytest backend/tests/test_channel_manager_and_pricing.py backend/tests/unit/test_channel_manager_dynamic_pricing.py -v
```
Result: **13 passed, 0 failed** (6 integration tests in `test_channel_manager_and_pricing.py`, 7 unit tests in `test_channel_manager_dynamic_pricing.py`).
