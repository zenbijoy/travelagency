# ShopnoJatra — Multi-Agent Ownership Matrix & Conflict Governance

**Document Owner**: Antigravity (CTO & Engineering Orchestrator)  
**Branch**: `integration/approved-baseline`  
**Audit Date**: 2026-12-01

---

## 1. Strict Subsystem Ownership

| Agent | Role | Exclusive Write Scope | Prohibited Scope |
|---|---|---|---|
| **Antigravity** | CTO, Architecture, Security Audits, Orchestration | `docs/architecture/*`, root governance (`pnpm-workspace.yaml`, `.gitignore`, `.env*` audit) | Direct feature coding in `backend/` or `apps/web-*` unless emergency security hotfix |
| **Cline** | Backend, Database, SaaS & Billing Lead | `backend/app/`, `backend/tests/`, `backend/scripts/`, `supabase/migrations/` | `apps/web-*`, `packages/design-*` |
| **Copilot** | Public Marketplace, API Client & CI/CD Lead | `apps/web-public/`, `packages/api-client/`, `packages/validation/`, `.github/workflows/` | `backend/`, `apps/web-agency/`, `apps/web-hotel/`, `apps/web-admin/` |
| **Kilo Code** | B2B/Admin Portals & Design System Lead | `apps/web-agency/`, `apps/web-hotel/`, `apps/web-admin/`, `packages/design-system/`, `packages/design-tokens/`, `packages/web-config/` | `backend/`, `apps/web-public/` |
| **Codex** | Web Architecture & Cross-Portal Web Implementation | Assigned web architecture refactors (via worktree, coordinated with Copilot/Kilo Code) | `backend/`, `supabase/` |
| **Blackbox** | Independent QA, Security Verification & API Docs | `backend/tests/` (review/QA), `apps/*/e2e/`, `docs/openapi.json` verification | Production app feature code |
| **Preserved Mobile** | Legacy/Active Expo Apps | `app/`, `src/`, `AGEN/`, `hotel/`, `rider/`, `packages/shared/` | Modified only via explicit Antigravity approval |

---

## 2. Active Working Tree Conflict & Dirty-State Analysis (`git status`)

As of 2026-12-01 on `integration/approved-baseline`, the working tree contains **uncommitted modifications and untracked files** across multiple agent boundaries simultaneously:

1. **Cline Scope (Uncommitted)**:
   - Modified: `backend/app/api/v1/endpoints/bookings.py`, `router.py`, `core/config.py`, `models/__init__.py`, `notifications/delivery/{push,sms}.py`, `services/ride_service.py`, `websockets/*`.
   - Untracked: `channel_manager.py`, `flight_gds.py`, `group_trips.py`, `otp.py`, `subscriptions.py`, `transit.py` (+ models, schemas, services, tests, and 4 migrations in `supabase/migrations/20261128_*`, `20261204_*`, `20261205_*`).
   - **Conflict Risk**: `channel_manager.py` was added and wired into `router.py` without `Depends(get_current_user)` or hotel membership checks, while `apps/web-hotel` (`pmsService.ts`) already added raw `fetch()` calls against it.
2. **Kilo Code Scope (Uncommitted)**:
   - Modified: `apps/web-admin/src/components/auth/AdminLoginView.tsx`, `apps/web-agency/src/components/layout/AgencyLayout.tsx`, `apps/web-hotel/src/{App.tsx,components/auth/HotelLoginView.tsx,components/layout/Sidebar.tsx,services/mockData.ts,services/pmsService.ts,types/pms.ts}`, `packages/design-system/src/Modal.tsx`, `docs/web/PHASE_6_SECURITY_VERIFICATION.md`.
   - Untracked: `apps/web-hotel/src/components/channel/`, `AiDynamicPricingSuite.tsx`, `types/channelManager.ts`, `docs/web/PHASE_7_*`, `docs/web/PHASE_9_*`.
   - **Conflict Risk**: Overlapping edits in `docs/web/PHASE_6_SECURITY_VERIFICATION.md` and `packages/design-system/src/Modal.tsx` alongside `apps/web-public` updates.
3. **Copilot Scope (Uncommitted)**:
   - Modified: `apps/web-public/` (25+ files including `lib/api.ts`, `BookingModal.tsx`, `e2e/public-web.spec.ts`), `packages/api-client/src/types.ts`, `pnpm-lock.yaml`.
   - Untracked: `apps/web-public/src/app/{compare,wishlist}/`, discovery components.
4. **Mobile (`src/`) Scope (Uncommitted)**:
   - Modified: `src/screens/{BusLiveTrackingScreen,FlightsScreen,GroupTripScreen,TrainLiveTrackingScreen,TrainsScreen}.tsx`, `src/services/{auth.ts,trip/groupTripService.ts}`.
   - Untracked: `GroupTripDepositModal.tsx`, `GroupTripWalletHub.tsx`, `flightGdsService.ts`, `transitTelemetryService.ts`, `groupWalletService.ts`.

---

## 3. Worktree & Branching Protocol

To prevent future overlapping edits:
- **Use isolated Git worktrees** for concurrent implementation:
  - `wt/cline-backend` → `agent/backend`
  - `wt/copilot-public-web` → `agent/copilot-web`
  - `wt/kilo-portals` → `agent/kilo-portals`
  - `wt/blackbox-qa` → `agent/quality`
- **Merge Order**: `Cline` (Backend + OpenAPI) → `Copilot` (`@shopnojatra/api-client` + `web-public`) → `Kilo Code` (`web-agency`, `web-hotel`, `web-admin`) → `Blackbox` (E2E & Security Gate).
- **Pre-Task Gate**: No agent may edit files outside its Exclusive Write Scope or commit without passing its subsystem typecheck/test suite.
