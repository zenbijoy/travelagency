# Phase 9 Hotel PMS Implementation Report

## Status

Phase 9 is not complete. The hotel portal contains a PMS interface, but its active `pmsService.ts` is an in-memory demo service backed by `mockData.ts`. It does not use the API client for the interface's core query and mutation paths. The portal is currently access-blocked by `HotelLoginView` because verified hotel membership is unavailable. This access block is necessary: the auth context has no verified session or server-resolved hotel identity.

## Verified implementation

- `apps/web-hotel/src/App.tsx` provides dashboard, rooms, reservations, housekeeping, rates, and reports views using React Query.
- `apps/web-hotel/src/services/pmsService.ts` contains seeded local data and local-only mutations; it also has optional live read helpers that return `null` on API errors.
- `packages/api-client/src/client.ts` exposes room matrix/units/update, check-in, housekeeping, and analytics operations.
- `backend/app/api/v1/endpoints/hotel_pms.py` provides server routes for room inventory, express check-in, folios/checkout, housekeeping, maintenance, rate rules, dynamic quotes, and analytics.
- `apps/web-hotel/src/context/HotelAuthContext.tsx` exposes no verified user or hotel ID; login/logout are no-ops. The current login screen denies access rather than creating a fake session.

## Not implemented / blocked

- No verified identity/property context is available to scope hotel API requests.
- Reservations list/detail/search/calendar APIs are not present in the hotel PMS client surface reviewed. Existing reservation records are mock data.
- Server check-in requires a booking reference and hotel ID; local quick check-in invents a guest, booking reference, passcode, payment, and folio and must not be treated as real.
- Checkout requires the real folio ID and authoritative balance; the local checkout path is not authoritative.
- Housekeeping list/transition routes exist, but UI mutation paths currently change local memory.
- Room matrix, unit updates, and analytics routes exist, but the app's primary queries still use local memory.
- Guest directory/profile and staff listing/assignment APIs are not available in the reviewed client surface.
- Rates have backend rate-rule routes; availability blocks and inventory locking need confirmed server endpoints before activation.
- Payout withdrawal and simulated revenue are not supported as hotel PMS operations by the reviewed contracts.

## Changed files

No source files were changed in this continuation. Existing concurrent edits were preserved.

## Next integration sequence

1. Provide verified hotel sign-in and server-resolved membership in the auth context.
2. Map API room matrix, room units, and analytics into UI models; remove seeded fallback and demo metrics.
3. Integrate housekeeping reads and state transitions, refreshing data only after server success.
4. Integrate reservation/booking lookup and check-in using server booking references.
5. Integrate folio lookup and checkout with server-returned folio data and settlement outcomes.
6. Implement remaining UI only after the corresponding backend contract exists; add contract and journey tests.
