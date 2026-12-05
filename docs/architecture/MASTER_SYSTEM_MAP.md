# ShopnoJatra — Master System Map

**Document Owner**: Antigravity (CTO & Principal Enterprise Architect)  
**Repository**: `https://github.com/zenbijoy/travelagency` (Branch: `integration/approved-baseline`)  
**Verification Basis**: Direct source inspection of `backend/`, `apps/web-*`, `packages/*`, `app/`, `src/`, `AGEN/`, `hotel/`, `rider/`, and `supabase/migrations/` (2026-12-01).

---

## 1. Ecosystem Topology

```mermaid
flowchart TB
    subgraph Clients["Client Applications"]
        MOB_USER["Consumer Mobile<br/>(Expo / React Native: app/, src/)"]
        MOB_AGEN["Agency Mobile<br/>(Expo: AGEN/)"]
        MOB_HOTEL["Hotel Mobile<br/>(Expo: hotel/)"]
        MOB_RIDER["Rider Mobile<br/>(Expo: rider/)"]
        WEB_PUB["Public Marketplace<br/>(Next.js 15: apps/web-public/)"]
        WEB_AGEN["Agency Portal<br/>(React/Vite: apps/web-agency/)"]
        WEB_HOTEL["Hotel PMS Portal<br/>(React/Vite: apps/web-hotel/)"]
        WEB_ADMIN["Admin Control Center<br/>(React/Vite: apps/web-admin/)"]
    end

    subgraph Shared["Shared Monorepo Packages"]
        API_CLIENT["@shopnojatra/api-client"]
        VALIDATION["@shopnojatra/validation"]
        TOKENS["@shopnojatra/design-tokens"]
        DS["@shopnojatra/design-system"]
        SHARED["@shopnojatra/shared"]
        WEB_CFG["@shopnojatra/web-config"]
    end

    subgraph Backend["FastAPI & Async Workers (backend/)"]
        API["FastAPI v1 Router<br/>(29 endpoint modules, /api/v1/*)"]
        WS["WebSockets<br/>(backend/app/websockets/)"]
        CELERY["Celery Workers & Beat<br/>(6 task modules)"]
    end

    subgraph Data["Data & External Services"]
        SUPA_AUTH["Supabase Auth (GoTrue JWT)"]
        PG[("PostgreSQL / Supabase<br/>(PgBouncer + RLS)")]
        REDIS[("Redis<br/>(Cache, Rate Limit, Celery Broker)")]
        R2["Cloudflare R2 (Presigned S3)"]
        PAY["Gateways: bKash, Nagad, Rocket, Stripe, Card"]
        GDS["Suppliers: Amadeus / Travelport / Transit"]
    end

    WEB_PUB & WEB_AGEN & WEB_HOTEL & WEB_ADMIN --> API_CLIENT --> API
    MOB_USER & MOB_AGEN & MOB_HOTEL & MOB_RIDER --> SUPA_AUTH
    MOB_USER & MOB_AGEN & MOB_HOTEL & MOB_RIDER --> API
    API --> PG
    API --> REDIS
    API --> CELERY
    API --> R2
    API --> PAY
    API --> GDS
    CELERY --> PG
    CELERY --> REDIS
```

---

## 2. Core Workflow Maps (14 Domains)

### 2.1 Customer Journey (Discovery → Booking → Ticket)
- **Frontend Entry Points**: `apps/web-public/src/app/page.tsx`, `search/page.tsx`, `flights/page.tsx`, `hotels/page.tsx`, `hotels/[id]/page.tsx`, `tours/page.tsx`, `components/BookingModal.tsx`; mobile `src/screens/HomeScreen.tsx`, `FlightsScreen.tsx`, `HotelsHomesScreen.tsx`, `BookingSystemScreen.tsx`.
- **Backend Endpoints**: `GET /api/v1/flights/search`, `GET /api/v1/hotels/search`, `GET /api/v1/hotels/{hotel_id}`, `GET /api/v1/hotels/{hotel_id}/rooms`, `GET /api/v1/itineraries`, `POST /api/v1/bookings/quote`, `POST /api/v1/bookings`, `GET /api/v1/bookings/{booking_id}/ticket`.
- **Service Layer**: `FlightService`, `HotelService`, `BookingService`, `BookingSaga`, `TicketService` (Ed25519 signing).
- **Database Tables**: `flights`, `flight_seats`, `hotels`, `hotel_rooms`, `itineraries`, `bookings`, `booking_items`, `booking_passengers`, `tickets`, `ticket_revocations`.
- **Authorization**: Discovery is public (`get_optional_user` or unauthenticated). Seat locking, booking creation, and ticket download require `get_current_user` + `require_tenant` (for `/api/v1/bookings`).
- **Events & Background Jobs**: `ticket_tasks` (PDF/QR generation), `notification_tasks`, `detect_incomplete_booking_recovery_task` (hourly).
- **Failure & Recovery**: `apps/web-public/src/lib/api.ts` currently blocks `submitBooking()` with `501` because `BookingCreateRequest` accepts client-supplied `unit_price: float` rather than redeeming a server-signed quote.

### 2.2 Agency Onboarding & Operations
- **Frontend Entry Points**: `apps/web-agency/` (currently gated by `AgencyLayout.tsx` showing "Portal access paused"); mobile `AGEN/src/screens/agency/`.
- **Backend Endpoints**: `POST /api/v1/kyc/documents/presign`, `POST /api/v1/kyc/submit`, `GET /api/v1/kyc/my-submission`, `GET /api/v1/agency/earnings/summary`, `GET /api/v1/agency/earnings/payouts`, `GET /api/v1/agency/earnings/statement`, `GET/POST /api/v1/bookings`.
- **Service Layer**: `KYCService`, `LedgerService`, `BookingService`, `TenantService`.
- **Database Tables**: `agencies`, `agency_bank_accounts`, `kyc_submissions`, `kyc_documents`, `tenant_memberships`, `bookings`, `ledger_accounts`, `ledger_entries`, `payouts`.
- **Authorization**: `require_agency` (`deps.py`), `require_tenant` (`X-Tenant-Id` validated against `TenantMembership` in DB).
- **Events & Background Jobs**: `check_expiring_kyc_documents_task` (daily 03:00 UTC), `weekly_create_payout_batch_task` (Sundays 00:00 UTC).
- **Failure & Recovery**: `apps/web-agency/src/context/AgencyContext.tsx` still initializes hardcoded `DEMO_TENANTS[0]` and `usr-1` behind the `AgencyLayout` gate; `agencyApi.ts` falls back silently to generated mock bookings on API failure.

### 2.3 Hotel Onboarding & PMS Operations
- **Frontend Entry Points**: `apps/web-hotel/` (currently gated by `HotelAuthContext.tsx` with `isAuthenticated: false` and `HotelLoginView.tsx`); mobile `hotel/`.
- **Backend Endpoints**:
  - `hotel_pms.py` (23 routes under `/api/v1/hotel-pms/...`): room matrix, units CRUD, express check-in/out, folios, housekeeping transitions, maintenance tickets, yield rate rules, analytics.
  - `channel_manager.py` (22 routes under `/api/v1/channel-manager/...`, uncommitted): OTA channels, mappings, double-booking locks, AI dynamic pricing, iCal feeds.
- **Service Layer**: `HotelPMSService`, `ChannelManagerService`, `AiDynamicPricingService`.
- **Database Tables**: `hotels`, `hotel_rooms`, `hotel_room_units`, `hotel_folios`, `hotel_housekeeping_tasks`, `hotel_maintenance_tickets`, `hotel_ota_connections`, `hotel_channel_mappings`, `hotel_double_booking_locks`, `hotel_ai_pricing_rules`, `hotel_ical_feeds`.
- **Authorization**: `hotel_pms.py` uses `Depends(get_current_user)` and service-level property checks. **CRITICAL GAP**: `channel_manager.py` routes currently omit `Depends(get_current_user)` and hotel membership checks.
- **Events & Background Jobs**: `detect_hotel_checkin_checkout_reminders_task` (daily 03:30 UTC).
- **Failure & Recovery**: `apps/web-hotel/src/services/pmsService.ts` uses in-memory mock arrays for primary CRUD and raw unauthenticated `fetch()` for channel-manager endpoints.

### 2.4 Admin Control Plane
- **Frontend Entry Points**: `apps/web-admin/` (currently gated by `AuthContext.tsx` returning `user: null` and `hasPermission: () => false`).
- **Backend Endpoints**: `admin_payouts.py` (`/api/v1/admin/payouts/batches*`), `kyc.py` (`/api/v1/kyc/admin/*`), `marketplace.py` (`/api/v1/admin/marketplace/providers/*`), `subscriptions.py` (`/api/v1/admin/plans*`).
- **Service Layer**: `LedgerService`, `KYCService`, `MarketplaceService`, `SubscriptionPlanService`.
- **Database Tables**: `admin_users`, `payout_batches`, `payouts`, `kyc_submissions`, `marketplace_providers`, `subscription_plans`, `plan_versions`.
- **Authorization**: `require_admin` / `require_admin_permission(perm)` in `deps.py`, backed exclusively by `admin_users` table.
- **Events & Background Jobs**: `nightly_ledger_integrity_check_task` (02:00 UTC), `weekly_create_payout_batch_task`.
- **Failure & Recovery**: `apps/web-admin/src/services/adminService.ts` still contains `AdminDataStore` with in-memory mock data and `getPayoutBatches` in `@shopnojatra/api-client` expects `StandardResponse<PayoutBatchResponse[]>` while backend returns `PaginatedResponse<PayoutBatchResponse>`.

### 2.5 Authentication & Authorization
- **Frontend Entry Points**: Supabase Auth JS (`@supabase/supabase-js` / `@supabase/ssr`) in `web-public` (`supabase-browser.ts`) and mobile `src/services/auth.ts`. Portals (`web-agency`, `web-hotel`, `web-admin`) are not yet wired to Supabase Auth + `/api/v1/auth/me`.
- **Backend Endpoints**: `POST /api/v1/auth/check-email`, `GET /api/v1/auth/me`, `GET /api/v1/auth/inspect-claims`, `POST /api/v1/otp/*` (`otp.py`, uncommitted).
- **Service Layer**: `decode_supabase_jwt` (`backend/app/core/security.py`), `get_current_user` / `require_admin` / `require_agency` / `require_tenant` (`backend/app/api/deps.py`), `UserRepository`, `AuthorizationService`.
- **Database Tables**: `auth.users`, `user_profiles`, `admin_users`, `agencies`, `hotel_staff`, `tenant_memberships`.
- **Authorization**: Zero-Trust DB resolution of admin/agency/hotel roles. **GAP**: `security.py` RS256 branch falls back to `SUPABASE_JWT_SECRET` when JWKS is unavailable instead of failing closed; `verify_aud` is disabled.

### 2.6 Tenant Isolation
- **Frontend Entry Points**: `X-Tenant-Id` header (optional when user has a single active membership; required when ambiguous).
- **Backend Endpoints**: All tenant-scoped endpoints using `Depends(require_tenant)` (e.g., `bookings.py`).
- **Service Layer**: `TenantService.resolve_tenant_context(db, user_id, x_tenant)` in `deps.py`.
- **Database Tables**: `tenants`, `tenant_memberships`, `tenant_registry` (cell assignment migration `20261127_tenant_registry_cell_assignment.sql`).
- **Authorization**: Validates `TenantMembership.status == 'active'`; raises `BadRequestError` on invalid UUID or non-member `X-Tenant-Id`. PostgreSQL RLS policies enforce `auth.uid()` scoping on direct Supabase queries.

### 2.7 Booking Lifecycle
- **Frontend Entry Points**: `apps/web-public/src/components/BookingModal.tsx` (blocked), `src/screens/BookingSystemScreen.tsx`.
- **Backend Endpoints**: `POST /api/v1/bookings`, `GET /api/v1/bookings`, `GET /api/v1/bookings/{id}`, `PATCH /api/v1/bookings/{id}/status`, `POST /api/v1/bookings/{id}/cancel`, `POST /api/v1/bookings/{id}/scan-ticket`.
- **Service Layer**: `BookingService` (uses `SELECT ... FOR UPDATE` row-level locking and idempotency keys), `BookingSaga`.
- **Database Tables**: `bookings`, `booking_items`, `booking_passengers`, `booking_events`, `flight_seats`, `hotel_rooms`.
- **Authorization**: `get_current_user` + `require_tenant`.
- **Events & Background Jobs**: `booking_events` outbox, `release_matured_bookings_task` (hourly), `detect_incomplete_booking_recovery_task`.

### 2.8 Inventory & Availability
- **Frontend Entry Points**: Public search pages, Hotel PMS room matrix (`apps/web-hotel`).
- **Backend Endpoints**: `/api/v1/flights/{id}/seats`, `/api/v1/flights/{id}/seats/{seat_id}/lock`, `/api/v1/hotels/{id}/rooms`, `/api/v1/hotel-pms/{hotel_id}/matrix`, `/api/v1/channel-manager/{hotel_id}/*`.
- **Service Layer**: `FlightService`, `HotelService`, `HotelPMSService`, `ChannelManagerService`.
- **Database Tables**: `flight_seats`, `hotel_rooms`, `hotel_room_units`, `hotel_double_booking_locks`.
- **Failure & Recovery**: Seat locks expire; double-booking locks in `channel_manager.py` lack auth guards.

### 2.9 Payments & Refunds
- **Frontend Entry Points**: `app/screens/payments.tsx`, `apps/web-public` (checkout disabled).
- **Backend Endpoints**: `POST /api/v1/payments/initiate`, `POST /api/v1/payments/webhook/{bkash|nagad|rocket|stripe|card}`.
- **Service Layer**: `PaymentService`, `verify_hmac_sha256` (`security.py`).
- **Database Tables**: `payments`, `payment_webhooks`, `refunds` (or booking status `refunded`), `ledger_entries`.
- **Authorization**: `initiate_payment` requires `get_current_user` + `X-Idempotency-Key`; webhooks verify constant-time HMAC-SHA256 signatures on raw body.
- **Failure & Recovery**: Idempotency keys prevent duplicate payment initiation; webhook replay protection via database transaction records.

### 2.10 Ledger & Settlements
- **Frontend Entry Points**: `apps/web-agency` (earnings), `apps/web-admin` (payout batches).
- **Backend Endpoints**: `/api/v1/agency/earnings/*`, `/api/v1/admin/payouts/batches*`.
- **Service Layer**: `LedgerService` (integer paisa math, zero-sum double-entry invariant).
- **Database Tables**: `ledger_accounts`, `ledger_entries`, `payout_batches`, `payouts`.
- **Events & Background Jobs**: `release_matured_bookings_task`, `weekly_create_payout_batch_task`, `nightly_ledger_integrity_check_task`.

### 2.11 Supplier Integrations
- **Frontend Entry Points**: `src/screens/FlightsScreen.tsx`, `TrainsScreen.tsx`, `BusLiveTrackingScreen.tsx`, `apps/web-hotel` channel manager.
- **Backend Endpoints**: `flight_gds.py` (`/api/v1/gds/*`), `transit.py` (`/api/v1/transit/*`), `channel_manager.py` (`/api/v1/channel-manager/*`).
- **Service Layer**: `FlightGdsService`, `TransitService`, `ChannelManagerService` (Amadeus/Travelport config in `config.py`).
- **Database Tables**: `flight_gds_bookings`, `transit_routes`, `hotel_ota_connections`, `hotel_channel_mappings`.
- **Failure & Recovery**: New uncommitted modules (`flight_gds.py`, `transit.py`, `channel_manager.py`) require end-to-end auth hardening and live sandbox verification.

### 2.12 Subscription & SaaS Monetization
- **Frontend Entry Points**: Not yet wired to any web portal (`web-agency`, `web-hotel`, `web-admin`).
- **Backend Endpoints**: `subscriptions.py` (`GET /api/v1/plans`, `GET /api/v1/plans/{slug}`, `POST/GET/PATCH /api/v1/admin/plans*`).
- **Service Layer**: `SubscriptionPlanService` (integer cents, immutable `plan_versions`).
- **Database Tables**: `subscription_plans`, `plan_versions` (`supabase/migrations/20261204_subscription_plans.sql`).
- **Authorization**: Public catalog sanitized via `PlanPublicResponse`; admin CRUD protected by `require_admin`.
- **Missing**: Tenant subscription lifecycle (`tenant_subscriptions`), entitlement engine, usage metering, invoicing, and subscription payment webhooks (per `SAAS_MONETIZATION_GAP_ANALYSIS.md`).

### 2.13 Notifications
- **Frontend Entry Points**: Mobile push (`expo-notifications`), in-app notifications.
- **Backend Endpoints**: `notifications.py` (55 routes for preferences, templates, triggers, analytics, suppression).
- **Service Layer**: `backend/app/notifications/delivery/{push.py,sms.py,email.py}` (SMTP, Twilio/GP/Banglalink SMS, Firebase FCM).
- **Database Tables**: `user_device_tokens`, `notification_events`, `notification_logs`, `notification_preferences`.
- **Events & Background Jobs**: `notification_tasks`, `travel_automation_tasks`, `price_alert_tasks`.

### 2.14 Reporting & Analytics
- **Frontend Entry Points**: `apps/web-admin` (platform GMV, audit logs), `apps/web-agency` (monthly statements), `apps/web-hotel` (PMS yield analytics).
- **Backend Endpoints**: `GET /api/v1/agency/earnings/statement`, `GET /api/v1/admin/payouts/batches/{id}/export-csv`, `GET /api/v1/hotel-pms/{hotel_id}/analytics`, `GET /api/v1/forecast/*`, `POST /api/v1/ml/recommend`.
- **Missing**: Backend endpoints for platform-wide admin GMV metrics, tenant directory, and server-side audit log retrieval.
