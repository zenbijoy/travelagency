# Phase 0: SaaS Monetization Gap Analysis

## Executive Summary

This gap analysis examines the existing ShopnoJatra backend codebase to identify what subscription and monetization infrastructure already exists, and what needs to be implemented in Phases 1-15.

## Gap Analysis Summary

| Category | Existing | Missing | Priority |
|---|---|---|---|
| Subscription Plans | Plan metadata in Tenant model | Full plan engine with versioning, pricing, features | P1 |
| Subscription Lifecycle | Booking state machine | Full subscription state machine | P1 |
| Entitlement Engine | Partial (booking limitations) | Centralized feature flags, plan-based access | P1 |
| Usage Metering | Partial (ledger-based) | Period-based aggregation, idempotent event ingestion | P2 |
| Billing & Invoices | None | Invoice generation, numbering, line items, taxes | P2 |
| Payment Integration | One-time bookings | Subscription payment initiation, renewal, webhook handling | P2 |
| Background Processing | 11 Celery tasks | Subscription renewal, trial expiration, overdue detection | P3 |
| API Endpoints | Bookings, payments, agency earnings | List plans, get subscription, create subscription | P3 |
| Tenant Security | Tenant isolation | Subscriptions scoped to tenant, authorized admins only | P3 |
| Documentation | 4 reports from Phases 1-4 | 10 new reports for SaaS monetization | P4 |
## Plan

### Phase 1: Subscription Plan Engine
- Create subscription_plans table with configurable pricing
- Create plan_versions table for plan evolution
- Implement plan CRUD with database-driven configuration
- Support monthly/annual pricing, trials, features, limits
- No hardcoded commercial pricing

### Phase 2: Subscription Lifecycle
- Implement subscription state machine (TRIALING/ACTIVE/PAST_DUE/SUSPENDED/CANCELLED/EXPIRED)
- Create/subscription start trial/activate/upgrade/downgrade/renew/cancel/reactivate
- Transaction-safe operations with row-level locking
- Idempotency keys for all operations
- Full audit trail
- Tenant ownership validation

### Phase 3: Entitlement Engine
- Database-driven entitlements per tenant
- Feature flags per plan
- Plan-based access control
- Tenant-specific overrides
- Effective date ranges
- Centralized permission checks
- Cached entitlement reads with safe invalidation
- Audit logging
