# Phase 7 Remaining Blockers

Date: 2026-11-28. Findings combine the Phase 7 source review with the checked-in Phase 6 API and security reports. Live endpoint behavior was not verified.

## Critical production blockers

1. **Portal authentication and authorization:** Agency, hotel, and admin portals still have no complete Supabase sign-in/session lifecycle connected to protected `GET /api/v1/auth/me`. Do not unlock their operational screens based on local role or tenant values. Verify server-resolved membership and permission enforcement before rendering protected data or actions.
2. **Persistent agency workflows:** The current backend contract does not provide all requested dashboard metrics, bookings, customers, packages, profile/settings, team, or payout-request capabilities. Existing mock-backed services remain in the repository but are behind the access gate. Add and verify the missing contracts before enabling those screens.
3. **Hotel PMS workflows:** The portal has no complete authenticated client integration. Verify hotel membership enforcement for every property-scoped endpoint and persistent support for all operations. Room assignment, staff directory/assignment, some rate/inventory, and payout workflows remain uncovered in the checked-in contract.
4. **Admin control center:** No authenticated API integration is connected in the web app. General platform metrics, tenant directories, payment/refund oversight, and server-managed audit records are missing or unverified. Client role state and local mock mutations cannot authorize admin actions.
5. **Public checkout:** The backend does not provide a verified server-generated quote and quote-redemption flow with persisted amount, payment idempotency, and authoritative booking status. Checkout must remain blocked until those contracts and payment behavior are verified.

## Data and listing limitations

- Public destination content remains an editorial static catalog; verify editorial claims and imagery and define a content maintenance source.
- Hotel and flight search availability, API currency behavior, pagination, and result freshness have not been checked against a live service.
- Itinerary requests returned connection-refused during builds in this environment. Public pages now present unavailable states, but live recovery and retry behavior have not been tested.
- Hotel review arrays and itinerary review/departure data are not fully represented by the connected API mapping. The public UI avoids showing generated fallback reviews or schedules.

## Verification limitations

- Playwright Chromium is missing, so browser journeys and responsive visual checks are still outstanding.
- No production environment, real user session, supplier response, payment, backend role enforcement, tenant isolation, or persisted mutation was exercised.
- The three B2B operational user journeys cannot be tested until the authentication and endpoint dependencies above are available.

## Recommended next implementation stage

1. Connect each portal to the supported Supabase session and server identity flow without changing backend contracts in the web phase; leave pages locked until membership and permissions are verified.
2. Build a route-to-OpenAPI capability list for agency, hotel, and admin, then enable only read or write workflows backed by verified endpoints.
3. Add the missing backend contracts in the backend project as a separately scoped task, including tenant and admin authorization tests.
4. Complete secure public quote/booking/payment contracts before enabling checkout.
5. Install the repository-matched Playwright browser in CI or the local test environment and rerun the browser journey and viewport/accessibility review.
