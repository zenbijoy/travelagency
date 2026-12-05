# Phase 9 Front Desk Report

## Status

Front desk workflows are not production-ready. The current app is blocked at login because verified hotel membership is not connected. The local demo service must not be used to confirm real check-ins or check-outs.

## Backend contracts verified

- Express check-in: `POST /api/v1/hotel-pms/check-in`, with hotel ID, booking reference, optional room unit, and identity verification fields. The response includes booking, room, folio, and key details.
- Folio lookup: `GET /api/v1/hotel-pms/folios/{folio_id}`.
- Checkout: `POST /api/v1/hotel-pms/folios/{folio_id}/charges`, supports charges, payment amount/method, and checkout flag; response is authoritative checkout summary.
- Hotel folio list: `GET /api/v1/hotel-pms/{hotel_id}/folios`.

## Blockers

- No verified hotel ID/session can be supplied by the current auth context.
- No reservation list, reservation detail, arrival/departure, or booking-reference lookup endpoint was found in the reviewed client/backend contracts.
- UI quick check-in fabricates identity, reference, passcode, payment, and folio in local memory.
- UI checkout accepts locally computed extra charges and local folio state.

## Required workflow

Resolve membership server-side, look up the real booking and folio, display backend state, require user confirmation, submit the supported operation, and refresh all affected queries after success. Until booking lookup and auth are available, arrival/departure and check-in/check-out should be shown as unavailable rather than simulated.
