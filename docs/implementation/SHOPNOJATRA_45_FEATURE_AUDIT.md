# ShopnoJatra — 45 ফিচার অডিট (বেস কমিট যাচাই)

- **রিপো:** `zenbijoy/travelagency`
- **ব্রাঞ্চ:** `feature/group-corporate-and-analytics`
- **কমিট:** `376bfb1417e9e84fcadb6835c98e2d04fce3e3cc` (2026-12-07)
- **অডিট তারিখ:** 2026-12-08
- **পদ্ধতি:** `/opt/hatch/bin/github call-read-tool` (read-only) দিয়ে `get_file_contents`, `list_commits`, `search_code` — কোড পড়ে যাচাই। main ছোঁয়া হয়নি, GitHub-এ কিছু পুশ করা হয়নি।
- **সীমা:** কোড পড়া হয়েছে, কিন্তু রিপো ক্লোন করে টেস্ট/বিল্ড চালানো হয়নি; লাইভ DB, Supabase, গেটওয়ে, SMS/FCM — কোনোটিতেই অ্যাক্সেস নেই। তাই টেস্ট-সংখ্যা বা "প্রোডাকশনে চলে" — এ-জাতীয় দাবি ডকুমেন্টের বরাতে লেখা হয়েছে, নিজে রান করে যাচাই করা হয়নি। `.env.local` git-ignored (`.gitignore`-এ `.env*`), তাই তার ভেতরের `DATABASE_URL` দাবি GitHub থেকে যাচাই করা যায় না।
- **গুরুত্বপূর্ণ নোট:** 45 ফিচারের মাস্টার প্রম্পটের পূর্ণ তালিকা এই অডিটরকে দেওয়া হয়নি। ফিচার নম্বর/নাম উদ্ধার করা হয়েছে (ক) `~/workspace/travelagency-45/phase1a|phase1b/push` সিবলিং কাজের ফাইল-হেডার থেকে (যেখানে "Feature N" লেখা আছে), (খ) `phase0/push/docs/implementation/MASTER_IMPLEMENTATION_PLAN.md` থেকে। **অডিটের রায় শুধু বেস কমিটের বিরুদ্ধে; সিবলিং `push/` ডিরেক্টরির কোড "ইমপ্লিমেন্টেড" হিসেবে গোনা হয়নি।** যে নম্বরগুলোর নাম কোথাও পাওয়া যায়নি (15, 16, 19, 21–27, 29–35, 37–41, 43, 44), সেগুলো `NOT_VERIFIED — নাম অজানা` হিসেবে চিহ্নিত; নাম বানানো হয়নি।

## স্ট্যাটাসের সংজ্ঞা

| স্ট্যাটাস | অর্থ |
|---|---|
| COMPLETE | ব্যাকএন্ড + ফ্রন্টএন্ড + মাইগ্রেশন + টেস্ট — কোডে আছে |
| PARTIALLY_IMPLEMENTED | মূল অংশ আছে, কিন্তু API/মডেল/UI/লাইভ-যাচাইয়ের কোনো বড় অংশ নেই |
| NOT_IMPLEMENTED | বেস কমিটে এন্ডপয়েন্ট/মডেল/UI নেই (সম্পর্কিত সার্ভিস থাকতে পারে) |
| BROKEN | কোড আছে কিন্তু যাচাই করা যায় এমন ত্রুটি আছে |
| BLOCKED_EXTERNAL_DEPENDENCY | কোড থাকলেও লাইভ কাজ করতে বাইরের ক্রেডেনশিয়াল/অ্যাকাউন্ট/ফিড লাগবে |
| REQUIRES_REFACTORING | কাজ করে কিন্তু নিরাপত্তা/চুক্তি-ভঙ্গের কারণে না বদলে চালু করা যায় না |
| NOT_VERIFIED | নাম/সংজ্ঞা না পাওয়ায় যাচাই করা যায়নি |

---

## 1. স্ট্যাক — আসল চিত্র (অনুমান নয়, কোড থেকে)

| বিষয় | যাচাই করা সত্য | প্রমাণ |
|---|---|---|
| রুট অ্যাপ | Expo 55 / React Native 0.83.10, React 19.2, Zustand, Zod; রুট `package.json` (`expo ~55.0.30`, `react-native 0.83.10`) | `package.json`, `README.md` |
| `apps/web-public` | **Next.js 15.5.6 (App Router)** — একমাত্র Next.js অ্যাপ | `apps/web-public/package.json` (`next ^15.5.6`), `next.config.js`, `src/app/` (about/account/auth/compare/destinations/flights/hotels/planner/search/tours/wishlist) |
| `apps/web-agency` | **Vite 6 + React 19 + TanStack Router**, Next.js নয় | `package.json` (`vite ^6.0.7`, `@tanstack/react-router`), `vite.config.ts`, `index.html` |
| `apps/web-hotel` | **Vite 6 + TanStack Router**, Next.js নয় | `package.json` (`vite ^6.1.0`), `vite.config.ts`, `index.html` |
| `apps/web-admin` | **Vite 6 + TanStack Router**, Next.js নয় | `package.json` (`vite ^6.0.7`), `vite.config.ts`, `index.html` |
| প্যাকেজ ম্যানেজার | **pnpm workspace** (`pnpm-workspace.yaml`: `.`, `AGEN`, `hotel`, `rider`, `packages/*`, `apps/*`; `pnpm-lock.yaml` 744 KB) — কিন্তু **মিশ্র**: `apps/web-hotel/package-lock.json` (100 KB, npm) কমিট করা, রুট স্ক্রিপ্ট `npm install`/`expo` ধাঁচের | `pnpm-workspace.yaml`, রুট `package.json`, `apps/web-hotel/package-lock.json` |
| ব্যাকএন্ড | Python FastAPI, SQLAlchemy 2.0 async, Pydantic v2, Redis, Celery; `uv` (`uv.lock` 568 KB, `pyproject.toml`) | `backend/app/main.py`, `backend/pyproject.toml`, `backend/requirements.txt` |
| DB/অথ | Supabase PostgreSQL, RLS মাইগ্রেশন; **66টি মাইগ্রেশন** `supabase/migrations/`-এ | মাইগ্রেশন তালিকা (20260603 → 20261218) |
| API | `backend/app/api/v1/router.py`-এ **52টি এন্ডপয়েন্ট মডিউল**; `backend/app/services/`-এ ~50টি সার্ভিস; `backend/tests/`-এ **58টি টেস্ট ফাইল** + `unit/` | ডিরেক্টরি তালিকা |
| শেয়ার্ড প্যাকেজ | `packages/api-client`, `validation`, `shared`, `design-system`, `design-tokens`, `web-config` | `packages/` |
| আলাদা মোবাইল অ্যাপ | রুট-লেভেল `AGEN/` (এজেন্সি), `hotel/` (হোটেল PMS), `rider/`, `app/` + `src/` (কনজিউমার) — সব Expo অ্যাপ, `apps/`-এর বাইরে | রুট তালিকা, `pnpm-workspace.yaml` |

### ভুল প্রমাণিত স্ট্যাক অনুমান (সবচেয়ে গুরুত্বপূর্ণ)

1. **"চারটি web অ্যাপই Next.js" — ভুল।** শুধু `web-public` Next.js; `web-agency`/`web-hotel`/`web-admin` Vite + TanStack Router। এদের ডেপ্লয়, SSR, রাউটিং, env (`VITE_*` বনাম `NEXT_PUBLIC_*`) আলাদা।
2. **"npm" — ভুল/অসম্পূর্ণ।** মূল ম্যানেজার pnpm, কিন্তু `web-hotel`-এ npm লকফাইল কমিট করা এবং রুট ডকুমেন্টেশন `npm install` বলে — দুই ম্যানেজারে ইনস্টল করলে ডুপ্লিকেট/ড্রিফট হবে।
3. **"submitBooking 501 ছোড়ে" — পুরনো (HEAD-এ আর সত্য নয়)।** `apps/web-public/src/lib/api.ts:436` এখন কোট ছাড়া `400` ছোড়ে, কোট থাকলে `POST /api/v1/bookings` ডাকে; `BookingModal.tsx` কোট ফেচ করে (`createQuote`) তারপর `bookings.create({quote_id...})` ও `payments.initiate` ডাকে। 501-এর উল্লেখ শুধু পুরনো ডকুমেন্টে (`docs/architecture/CTO_EXECUTIVE_REPORT.md`, `PHASE_0_1_INDEPENDENT_AUDIT.md` — দুটোই 2026-12-01, HEAD 2026-12-07-এর আগের)।
4. **"ক্লায়েন্টের `unit_price` বিশ্বাস করা হয়" — ওয়েবে ভুল, মোবাইলে/লিগ্যাসি পথে সত্য।** ওয়েব কোট-পথে `unit_price` উপেক্ষিত; কিন্তু `BookingService.create_booking` (লিগ্যাসি, কোট ছাড়া) এখনো `item.unit_price` থেকে দাম নেয় (নিচে F4), আর মোবাইল `src/store/bookingStore.ts:354` ক্লায়েন্ট-হিসাব `unitPrice/totalPrice` পাঠায়, কোট পাঠায় না।
5. **"PHASE_5: GO (PRODUCTION APPROVED)" — বাতিল।** একই রিপোতে `docs/architecture/CTO_EXECUTIVE_REPORT.md` ও `docs/architecture/PHASE_0_1_INDEPENDENT_AUDIT.md` (2026-12-01) স্পষ্ট **NO-GO** দিয়েছে; `PHASE_5_REMEDIATION_REPORT.md` (2026-11-27) "GO" দাবি করলেও তার অনেক "ফিক্স" পরের অডিটে আবার খোলা পাওয়া গেছে।
6. **"config.py-তে হার্ডকোডড সিক্রেট ফলব্যাক আছে" — পুরনো।** বর্তমান `backend/app/core/config.py:124-126`-এ `TICKET_SIGNING_PRIVATE_KEY: Optional[str] = None` — কোনো হার্ডকোডড ফলব্যাক নেই; পুরনো কম্প্রোমাইজড হেক্স এখন `insecure_secrets` ব্লকলিস্টে (`d18574…`, `70b511…`)। তবে webhook secret না থাকলে প্রোডাকশন স্টার্টআপ আটকায় না (নিচে F9)।
7. **"পোর্টালগুলো অফলাইন/লকড, `/api/v1/auth/me` ওয়্যার হয়নি" — পুরনো।** `apps/web-admin/src/lib/authClient.ts` (`verifyAdminSession` → `client.auth.me()`, `is_active_admin` গেট), `web-hotel/src/context/HotelAuthContext.tsx` (`me.hotel_id`), `web-agency/src/context/AgencyContext.tsx` (শুধু `/api/v1/auth/me` থেকে ভেরিফায়েড টেন্যান্টে `switchTenant`) — সব ওয়্যারড; `sessionStorage` টোকেন, JWT `exp` চেক, Supabase refresh-token rotation আছে।
8. **"channel_manager-এ auth নেই" — পুরনো।** `backend/app/api/v1/endpoints/channel_manager.py`-র সব রুটে `Depends(get_current_user)` আছে এবং সার্ভিস `verify_hotel_channel_access` (HotelStaff/AdminUser) এনফোর্স করে (`docs/security/CHANNEL_MANAGER_SECURITY_VERIFICATION.md` অনুযায়ী)।
9. **"সব টেবিলে RLS আছে" — ভুল।** `supabase/migrations/20261206_ai_travel_discovery_and_planner.sql`-এ `destinations`, `discovery_wishlist_items`, `discovery_search_history`-তে `ENABLE ROW LEVEL SECURITY` বা পলিসি **নেই** (PHASE_0_1-এর P0, HEAD-এও খোলা)। বিপরীতে `20261218_group_corporate_travel_and_agency_analytics.sql`-এ RLS ENABLE + 6টি পলিসি আছে।
10. **টেস্ট-সংখ্যার দাবি পরস্পরবিরোধী।** `IMPLEMENTATION_PROGRESS.md`: 124; `docs/PHASE_5_REMEDIATION_REPORT.md`: 254/254; `PHASE_0_1_INDEPENDENT_AUDIT.md`: 322/322; `docs/security/PHASE_0_EXECUTION_REPORT.md`: 333-এর কথা বলে। কোনোটিই এই অডিটে রান করে যাচাই করা হয়নি — সংখ্যা হিসেবে নয়, ফাইল-তালিকা (58টি টেস্ট ফাইল) হিসেবে নিতে হবে।

---

## 2. ব্যাকএন্ড — কোড পড়ে যাচাই করা সত্য

### 2.1 কোট (quote) চুক্তি — বাস্তবে আছে (ওয়েব পথ)

- `POST /api/v1/bookings/quotes` + `GET /api/v1/bookings/quotes/{quote_id}` (`backend/app/api/v1/endpoints/bookings.py:31-71`): সার্ভার ক্যাটালগ (HotelRoom/Flight/Itinerary) যাচাই করে integer-paisa হিসাব করে (`Decimal`, `ROUND_HALF_UP`), 15 মিনিট মেয়াদ।
- `POST /api/v1/bookings` (`bookings.py:76-100`): `quote_id` না থাকলে `400`; `BookingService.redeem_quote_and_create_booking` (`booking_service.py:314`): idempotency চেক → `SELECT ... FOR UPDATE` দিয়ে কোট লক → মালিকানা (`quote.user_id`, `tenant_id`) যাচাই → redeemed হলে `409`, মেয়াদোত্তীর্ণ হলে `410 QUOTE_EXPIRED` → ইনভেন্টরি `FOR UPDATE` লক করে পুনঃযাচাই।
- `BookingCreateRequest.quote_id` এখনও `Optional` (স্কিমা-স্তরে), কিন্তু এন্ডপয়েন্ট 400 দিয়ে আটকায়; `BookingItemCreate.unit_price` `Optional` + "Deprecated: ignored" লেখা — **কোট-পথে উপেক্ষিত**।
- `docs/architecture/BOOKING_QUOTE_CONTRACT_STATUS.md`-এর দাবি (32টি টার্গেটেড টেস্ট) কোডের সঙ্গে মেলে; `backend/tests/test_booking_quote_contract.py` (17,543 বাইট) আছে।

### 2.2 পেমেন্ট / ওয়েবহুক — HMAC আছে, কিন্তু টাকার যাচাইয়ে গুরুতর ফাঁক (F1, F2, F5, F6)

- ওয়েবহুক: `POST /api/v1/payments/webhook/{bkash,nagad,rocket,stripe,card}` (`payments.py`): raw body-তে HMAC-SHA256 যাচাই (`backend/app/core/security.py:190` `verify_hmac_sha256` — সিগনেচার বা সিক্রেট খালি হলে `False`, fail-closed)। `PaymentService.process_*_webhook`-এ `(provider, transaction)` idempotency-key চেক আছে।
- **F1 [CRITICAL] — `amount_paid` কখনো যাচাই হয় না।** `PaymentService._execute_atomic_payment_confirmation(db, provider, transaction_id, booking_reference, amount_paid, ...)` (`payment_service.py:141`) `amount_paid` প্যারামিটার নেয়, কিন্তু ফাংশনের ভেতরে কোথাও `locked_booking.final_price`-এর সঙ্গে তুলনা করে না; সরাসরি `amount=locked_booking.final_price` লিখে বুকিং `CONFIRMED` করে, কমিশন ও লয়াল্টি দেয়। অর্থাৎ HMAC-বৈধ কিন্তু কম-টাকার (বা আংশিক) কলব্যাকেও পুরো বুকিং কনফার্ম হয়।
- **F2 [HIGH] — রিপ্লে ওয়েবহুকে কমিশন + লয়াল্টি আবার দেওয়া হয়।** কমিশন (`credit_commission`, `payment_service.py:245`) ও লয়াল্টি (`award_points`, `:261`) `if transitioned_to_confirmed:` ব্লকের **বাইরে** — প্রতি ওয়েবহুক কলে চলে। `AgencyCommission.transaction_reference` UNIQUE হলে দ্বিতীয়বার 500-এরর হয় (ডকুমেন্টে উল্লেখ আছে)।
- **F5 [HIGH] — ওয়েবহুক idempotency check-then-insert রেস।** `process_bkash_webhook` (`payment_service.py:439-488`): প্রথমে `check_webhook_idempotency` (শুধু `status == "processed"` হলে early-return), তারপর কনফার্ম, **তারপর** `record_webhook_log(status="processed")` + `db.commit()`। দুটি কনকারেন্ট ডেলিভারি দুটোই চেক পেরিয়ে যায়; "processed" লগ লেখা হয় কনফার্মেশনের পরে।
- **F6 [HIGH] — লেজারে dedupe নেই।** `LedgerService.record_payment` (`ledger_service.py:148-233`) প্রতিবার নতুন `uuid4()` `transaction_group` বানায়; একই (booking, payment) বারবার ডাকলে আবার এন্ট্রি পড়ে। `Booking.idempotency_key`-এও DB UNIQUE ব্যাকস্টপ নেই (F7)।
- **F9 [MEDIUM/HIGH] — প্রোডাকশনে webhook secret না থাকলে স্টার্টআপ আটকায় না।** `config.py:373-390`-র লুপে খালি সিক্রেটের জন্য কোনো violation যোগ হয় না (শুধু non-empty-কিন্তু-দুর্বল সিক্রেটে violation); ফলে সার্ভার চালু হয়, আর HMAC fail-closed হওয়ায় **সব** ওয়েবহুক 401 খায় — পেমেন্ট কখনো কনফার্ম হয় না, কিন্তু তা প্রথম আসল পেমেন্টে ধরা পড়ে।
- **BLOCKED_EXTERNAL_DEPENDENCY — লাইভ গেটওয়ে re-query নেই।** `PaymentService`-এ গেটওয়েতে টাকা যাচাই করে (bKash execute/query, Nagad verify, SSLCommerz validation, Stripe PaymentIntent retrieve) এমন কোনো verifier নেই; শুধু HMAC + কলব্যাক পেলোডের উপর নির্ভর। Sandbox/live ক্রেডেনশিয়াল ছাড়া end-to-end পেমেন্ট যাচাই অসম্ভব।

### 2.3 বুকিং স্টেট মেশিন — মালিক নিজেই CONFIRMED করতে পারে (F3, CRITICAL)

- `PATCH /api/v1/bookings/{id}/status` (`bookings.py:225-260`): মালিক (`is_owner`) বা অ্যাডমিন অনুমোদিত; `PENDING_PAYMENT → CONFIRMED` বৈধ ট্রানজিশন।
- `BookingService.transition_status` (`booking_service.py:798-870`): `target_status == CONFIRMED` হলে যেকোনো `payment_transaction_id` দিলেই **যাচাই ছাড়া** `BookingPayment(payment_status="completed", amount=booking.final_price)` বানিয়ে দেয় + টিকিট ইস্যু করে। **অর্থাৎ বুকিং মালিক টাকা না দিয়ে নিজের বুকিং CONFIRMED করতে পারে।**
- **F4 [HIGH] — লিগ্যাসি `create_booking` এখনো ক্লায়েন্ট দাম নেয়।** `booking_service.py:564` কোট থাকলে redeem-পথে যায়, কিন্তু কোট না থাকলে: হোটেল/ফ্লাইটে ক্যাটালগ দাম নেয়, তবে `TOUR/PACKAGE`-এ `itin.estimated_budget` না থাকলে `elif item.unit_price is not None: authoritative_unit_paisa = _to_paisa(item.unit_price)` (`:651-656`), আর অন্য টাইপেও `unit_price` ফলব্যাক আছে। ওয়েব এন্ডপয়েন্ট কোট বাধ্যতামূলক করলেও এই সার্ভিস-পথ (মোবাইল/সরাসরি কলার) খোলা।
- **F8 [HIGH] — ডুপ্লিকেট রুট + ownership চেক নেই।** `POST /{booking_id}/confirmation-dispatch` **দুবার** ডিফাইন করা (`bookings.py:318` ও `:415`; দ্বিতীয়টি প্রথমটিকে ছায়া দেয়)। দুটোতেই শুধু `get_current_user` — `booking.user_id` বনাম `current_user.id` তুলনা নেই। যেকোনো লগইন করা ইউজার যেকোনো বুকিংয়ের SMS (Grameenphone/Banglalink)/FCM কনফার্মেশন পাঠাতে পারে।
- **F10 [MEDIUM] — redeem-এর মাঝখানে `db.commit()`।** `redeem_quote_and_create_booking` (`booking_service.py:375-388`): মেয়াদোত্তীর্ণ কোটে `quote.status = "expired"; await db.commit(); raise 410` — ট্রানজাকশন অ্যাটমিসিটি ভাঙে।

### 2.4 Auth / টেন্যান্ট / RLS

- `GET /api/v1/auth/me` আছে (`auth.py`); `get_current_user` (`deps.py:31`) JWT ডিকোড করে DB থেকে রোল/এজেন্সি/হোটেল/টেন্যান্ট রিসলভ করে (JWT ক্লেইম থেকে রোল নেয় না)। `decode_supabase_jwt` (`security.py:84`): RS256 JWKS-ফেল-ক্লোজড, HS256-এর সঙ্গে মেশায় না।
- `require_tenant` / `get_tenant_context`: `X-Tenant-Id` অন্ধভাবে বিশ্বাস করা হয় না — `TenantService.resolve_tenant_context` মেম্বারশিপ যাচাই করে (ডকুমেন্ট + `deps.py:263-316` অনুযায়ী)।
- RLS: `bookings`, `booking_quotes`, `booking_payments`, `ledger_entries`, `payment_webhook_logs`-এ ENABLE আছে (আগের হার্ডেনিং মাইগ্রেশন)। **কিন্তু `20261206` discovery টেবিলে RLS নেই (উপরে §1.9)** — এছাড়া `discovery_wishlist_items`/`discovery_search_history`-র `user_id`-তে `auth.users`-এর FK-ও নেই।
- সাবস্ক্রিপশন/এনটাইটেলমেন্ট: `subscriptions.py` + `subscription_lifecycle.py` (বর্তমান সাবস্ক্রিপশন, প্ল্যান বদল, বাতিল, এনটাইটেলমেন্ট চেক/ওভাররাইড, usage রেকর্ড) + `subscription_plan_service.py` (integer cents, immutable `plan_versions`) — আছে।

### 2.5 গ্রুপ / করপোরেট / অ্যানালিটিক্স — বেসে আছে (এই ব্রাঞ্চের কাজ)

- **গ্রুপ ট্রিপ (বন্ধুদের):** `group_trips.py` (`/api/v1/group-trips`): তৈরি/তালিকা/জয়েন, শেয়ার্ড escrow ওয়ালেট (ডিপোজিট, শেয়ার্ড ওয়ালেট থেকে বুকিং, খরচ, সেটেলমেন্ট, রিফান্ড) — `group_trip_escrow_service.py` (42 KB), `group_trip_service.py`, মাইগ্রেশন `20261205_group_trip_escrow_wallet_and_split.sql`, `20260615_collaborative_group_trips.sql`; টেস্ট `test_group_trip_balances.py`, `test_group_trip_escrow.py`।
- **করপোরেট গ্রুপ:** `admin_corporate_groups.py` (`/api/v1/admin/corporate-groups`, 10 রুট): গ্রুপ CRUD, মেম্বার, বুকিং, approval (`decide_corporate_group_approval`), ইনভয়েস, পেমেন্ট রেকর্ড — `corporate_group_service.py` (22 KB), মডেল `corporate_group.py`, মাইগ্রেশন `20261218_group_corporate_travel_and_agency_analytics.sql` (RLS সহ); টেস্ট `test_corporate_groups_and_agency_analytics.py`।
- **এজেন্সি অ্যানালিটিক্স:** `admin_agency_analytics.py` + `admin_analytics.py` (50 KB) + `agency_analytics_service.py` (13 KB) + `agency_earnings.py` — টপ-সেলিং প্যাকেজ/কমিশন/রিটার্নিং কাস্টমার ড্যাশবোর্ডের ব্যাকএন্ড আছে; `web-admin`/`web-agency`-তে UI আছে বলে দাবি, কিন্তু এই অডিটে প্রতিটি চার্ট রান করে যাচাই হয়নি।
- **রিভিউ:** `admin_reviews.py` (মডারেশন: approve/reject/hide/flag/spam/reply/delete + অ্যানালিটিক্স) + `review.py` মডেল + `vibe_analyzer.py` (সেন্টিমেন্ট/স্প্যাম) + টেস্ট `test_reviews_support_fraud_analytics.py` — কিন্তু **কাস্টমার-মুখী পাবলিক রিভিউ এন্ডপয়েন্ট রাউটারে নেই** (শুধু `/admin/reviews`)।
- **ফ্লাইট ট্র্যাকিং:** `flight_gds.py` + `flight_gds_service.py` (Amadeus, Travelport ফলব্যাক; `AMADEUS_BASE_URL` ডিফল্ট test API) + `transit.py` (রেলওয়ে লাইভ স্ট্যাটাস, বাস/লঞ্চ GPS সিঙ্ক) + `travel_intelligence.py` (journey monitor, disruption event, alternative decision)। লাইভ ডেটা Amadeus/Aviationstack কী + রেলওয়ে ফিডের উপর নির্ভরশীল; রেলওয়ের কোনো পাবলিক লাইভ API নেই (ডকুমেন্ট অনুযায়ী "Permitted Feeds & Admin Verified Updates", confidence স্কোর সহ) — **BLOCKED_EXTERNAL_DEPENDENCY**।
- **প্রাইস অ্যালার্ট:** `price_alerts.py` (fare calendar, CRUD) + `price_alert_service`/`price_forecast.py` + `price_alert_tasks.py` (Celery) + টেস্ট `test_price_alerts.py` (ঢাকা quiet hours, dedup উইন্ডো) — আছে।
- **অফলাইন:** মোবাইলে `src/services/offline/offlineQueueService.ts`, `offlineGuideService.ts`, `OfflineSurvivalScreen.tsx`, `.maestro/04_offline_eticket.yaml`; ব্যাকএন্ডে অফলাইন টিকিট (Ed25519, `ticket_service.py`, `tickets.py` revocation sync, মাইগ্রেশন `20261215_offline_tamper_proof_tickets.sql`)। **ওয়েব-পাবলিকে কোনো service worker/PWA নেই** (`serviceWorker` সার্চে 0 হিট)।
- **ডকুমেন্ট:** KYC ডকুমেন্ট (`kyc.py`, `kyc_service.py`) + `storage.py` (R2 presigned upload: PDF/PNG/JPG, 5 MB; presigned download 5 মিনিট, owner-prefix চেক) + মোবাইল `DigitalPassportScreen.tsx`। **আলাদা "ডকুমেন্ট ওয়ালেট" এন্ডপয়েন্ট/মডেল বেসে নেই।**
- **নোটিফিকেশন:** `notifications.py` (144 KB) + `notifications/` (events/outbox/delivery/rules/worker) + টেস্ট 4টি ফাইল (49 KB পর্যন্ত) — আউটবক্স প্যাটার্ন আছে; SMS/FCM ডেলিভারি লাইভ যাচাই হয়নি।

### 2.6 ডকুমেন্ট বনাম কোড — অসঙ্গতি

- `docs/PHASE_5_REMEDIATION_REPORT.md` (2026-11-27) "GO (PRODUCTION APPROVED)" বলে; `docs/architecture/CTO_EXECUTIVE_REPORT.md` + `PHASE_0_1_INDEPENDENT_AUDIT.md` + `PRODUCTION_READINESS_SCORECARD.md` (2026-12-01) **NO-GO** বলে। পরের তিনটির অনেক ফাইন্ডিং HEAD-এ ঠিক হয়েছে (কোট রিডেম্পশন, চ্যানেল ম্যানেজার auth, পোর্টাল `/auth/me`, RS256 fail-closed, সিক্রেট ফলব্যাক অপসারণ), কিন্তু F1–F10 ও RLS-গ্যাপ এখনো খোলা — তাই "GO" দাবিটি বাতিল বলে ধরতে হবে।
- `docs/architecture/*` ফাইলে Windows লোকাল পাথ (`file:///c:/Users/24030/...`) হার্ডকোড করা — ডকুমেন্টেশন-মাত্র, কোড নয়।
- `docs/openapi.json` (1,060,553 বাইট) আছে; তা বর্তমান রাউটারের সঙ্গে সিঙ্ক করা কি না যাচাই হয়নি।

---

## 3. 45 ফিচারের স্ট্যাটাস টেবিল (বেস কমিট 376bfb14-এর বিরুদ্ধে)

> নামের উৎস: ফিচার 1–7 `phase1a/push` হেডার; 8–14, 17, 18, 20, 28, 36, 42, 45 `phase1b/push` হেডার; বাকিগুলোর নাম মাস্টার প্রম্পটে ছিল না বলে অজানা।

| # | ফিচার | স্ট্যাটাস | বিদ্যমান ফাইল (বেস) | ঘাটতি / ঝুঁকি / নির্ভরতা |
|---|---|---|---|---|
| 1 | প্রাইস ওয়াচ (price watch) | PARTIALLY_IMPLEMENTED | `backend/app/models/price_alert.py`, `api/v1/endpoints/price_alerts.py`, `services/price_forecast.py`, `tasks/price_alert_tasks.py`, `tests/test_price_alerts.py`, মাইগ্রেশন `20260615_price_alerts_and_snapshots.sql` | প্রতি-ইভ্যালুয়েশন durable রেকর্ড নেই (cooldown/dedup শুধু `last_notified_at`-এর উপর); লাইভ ফেয়ার ফিড যাচাই হয়নি |
| 2 | মাল্টি-সিটি ট্রিপ | PARTIALLY_IMPLEMENTED | `api/v1/endpoints/itineraries.py`, `models/itinerary.py`, `services/booking_saga.py`, মোবাইল AI ট্রিপ প্ল্যানার (`discovery_service.py`) | আলাদা মাল্টি-সিটি এন্ডপয়েন্ট/মডেল নেই; লেগ-ভিত্তিক কোট/ইনভেন্টরি লক নেই |
| 3 | লাইভ ট্রিপ ট্র্যাকিং | PARTIALLY_IMPLEMENTED + BLOCKED_EXTERNAL_DEPENDENCY | `api/v1/endpoints/travel_intelligence.py`, `flight_gds.py`, `transit.py`, `services/flight_gds_service.py`, `services/travel_intelligence/` | লাইভ ডেটা Amadeus/Aviationstack কী ছাড়া মক/ফলব্যাক; রেলওয়ের পাবলিক লাইভ API নেই; গেট/স্ট্যাটাস কখনো বানানো হয় না (ডকুমেন্ট অনুযায়ী) — ভালো, কিন্তু লাইভ যাচাই BLOCKED |
| 4 | অফলাইন সিঙ্ক | PARTIALLY_IMPLEMENTED | মোবাইল `src/services/offline/offlineQueueService.ts`, `offlineGuideService.ts`, `src/screens/OfflineSurvivalScreen.tsx`; ব্যাকএন্ড `api/v1/endpoints/tickets.py` (revocation sync), `services/ticket_service.py`, মাইগ্রেশন `20261215_offline_tamper_proof_tickets.sql` | **web-public-এ অফলাইন নেই** (service worker 0 হিট); "already-booked artefacts only" সিঙ্ক API নেই; অফলাইন মিউটেশন রিপ্লে/কনফ্লিক্ট নীতি নেই |
| 5 | ডকুমেন্ট ওয়ালেট | PARTIALLY_IMPLEMENTED | `api/v1/endpoints/storage.py` (R2 presigned upload/download), `api/v1/endpoints/kyc.py`, `services/storage_service.py`, মোবাইল `DigitalPassportScreen.tsx` | আলাদা ডকুমেন্ট-ওয়ালেট এন্ডপয়েন্ট/মডেল/মেয়াদ-সতর্কতা নেই; শুধু KYC + জেনেরিক স্টোরেজ |
| 6 | কারেন্সি ও খরচ (currency & expenses) | PARTIALLY_IMPLEMENTED | `services/discovery_service.py:calculate_budget_estimate` (Decimal, ROUND_HALF_UP, ভুয়া FX রেট বানায় না), `models/personalization.py` | খরচ ট্র্যাকিং এন্ডপয়েন্ট/মডেল নেই; মাল্টি-কারেন্সি পেমেন্ট/রিফান্ড ফ্লো নেই; FX রেট সোর্স নেই |
| 7 | আবহাওয়া-ভিত্তিক প্যাকিং লিস্ট | NOT_IMPLEMENTED | (সম্পর্কিত) মোবাইল `src/services/openMeteoService.ts`, `services/travel_intelligence/`-এ `WeatherDisruptionProvider` | প্যাকিং-লিস্ট মডেল/এন্ডপয়েন্ট/UI কিছুই নেই; forecast বনাম climate baseline পার্থক্য করার ব্যবস্থা নেই |
| 8 | ভার্চুয়াল ট্যুর / 360 হোটেল মিডিয়া | NOT_IMPLEMENTED | (সম্পর্কিত) `api/v1/endpoints/tourism_images.py`, `services/tourism_image_intelligence/` | 360/ভার্চুয়াল-ট্যুর মডেল, এন্ডপয়েন্ট, ভিউয়ার নেই |
| 9 | পাবলিক রিভিউ, রেটিং ও ট্রাভেল স্টোরি | PARTIALLY_IMPLEMENTED | `api/v1/endpoints/admin_reviews.py` (মডারেশন + অ্যানালিটিক্স), `models/review.py`, `services/vibe_analyzer.py`, `tests/test_reviews_support_fraud_analytics.py` | **কাস্টমার-মুখী পাবলিক রিভিউ এন্ডপয়েন্ট রাউটারে নেই** (শুধু `/admin/reviews`); স্টোরি মডেল নেই |
| 10 | জরুরি সহায়তা / SOS | NOT_IMPLEMENTED | (সম্পর্কিত) `services/incident_alert_service.py`, `api/v1/endpoints/monitoring.py` | `/emergency` এন্ডপয়েন্ট, SOS মডেল, ভেরিফায়েড দেশভিত্তিক নম্বর API — কিছুই নেই (সার্চে `sos_alert`/`/emergency` 0 হিট) |
| 11 | বাংলা ভয়েস অ্যাসিস্ট্যান্ট | NOT_IMPLEMENTED | (সম্পর্কিত) `services/gemini_service.py`, `services/nlp_service.py` (Banglish entity extraction), মোবাইল অডিও সার্ভিস | ভয়েস এন্ডপয়েন্ট/সেশন মডেল নেই; ভয়েস কমান্ড → বুকিং-এর অনুমোদন-প্রবাহ নেই। নিয়ম: কখনো "Muse" ব্র্যান্ডিং নয় |
| 12 | অ্যাক্সেসিবিলিটি / ইনক্লুসিভ ট্রাভেল | NOT_IMPLEMENTED | — | `wheelchair` সার্চে 0 হিট; হোটেল/ট্যুরের অ্যাক্সেসিবিলিটি মেটাডেটা মডেল/এন্ডপয়েন্ট নেই |
| 13 | ডায়নামিক বান্ডল (ফ্লাইট+হোটেল+ট্যুর) | NOT_IMPLEMENTED | (সম্পর্কিত) `services/booking_saga.py`, `api/v1/endpoints/itineraries.py` | বান্ডল প্রাইসিং/এন্ডপয়েন্ট/মডেল নেই; মাল্টি-সার্ভিস সাগা আছে কিন্তু তা বান্ডল-কম্বো নয় |
| 14 | ফ্ল্যাশ সেল / প্রোমো | PARTIALLY_IMPLEMENTED | `api/v1/endpoints/admin_coupons.py`, `services/coupon_service.py`, `models/coupon.py`, মাইগ্রেশন `20261213_coupons_campaigns_redemptions.sql` | সময়-সীমাবদ্ধ ফ্ল্যাশ-সেল এন্ডপয়েন্ট/মডেল নেই; কুপন আছে, ফ্ল্যাশ সেল নেই |
| 15 | — (নাম অজানা) | NOT_VERIFIED | — | মাস্টার প্রম্পটের এই নম্বরের নাম অডিটরকে দেওয়া হয়নি; বানিয়ে লেখা হয়নি |
| 16 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 17 | ডিমান্ড/রেভিনিউ ফোরকাস্ট (অ্যানালিটিক্স) | PARTIALLY_IMPLEMENTED | `api/v1/endpoints/forecast.py`, `services/price_forecast.py` (Holt smoother, occupancy velocity), `services/surge_service.py`, `api/v1/endpoints/admin_analytics.py` | deterministic ফোরকাস্ট এন্ডপয়েন্ট নেই; পূর্বাভাস বনাম বাস্তব তুলনা/ট্র্যাকিং নেই |
| 18 | ফ্রড ডিটেকশন | PARTIALLY_IMPLEMENTED | `api/v1/endpoints/admin_fraud.py`, `services/fraud_engine.py`, `models/fraud.py`, `tests/test_reviews_support_fraud_analytics.py` | deterministic রুল-ইভ্যালুয়েশন এন্ডপয়েন্ট নেই; অ্যাডমিন-মুখী, কাস্টমার-ফ্লোতে গার্ড হিসেবে বাঁধা নয় |
| 19 | — (নাম অজানা) | NOT_VERIFIED | — | মাস্টার প্রম্পটের এই নম্বরের নাম অডিটরকে দেওয়া হয়নি |
| 20 | সাপোর্ট সেন্টার (কাস্টমার-মুখী) | PARTIALLY_IMPLEMENTED | `api/v1/endpoints/admin_support.py`, `models/support.py`, `tasks/support_tasks.py` | কাস্টমার-মুখী টিকিট API রাউটারে নেই (শুধু `/admin/support`); SLA/স্ট্যাটাস-ট্র্যাকিং UI নেই |
| 21 | — (নাম অজানা) | NOT_VERIFIED | — | মাস্টার প্রম্পটের এই নম্বরের নাম অডিটরকে দেওয়া হয়নি |
| 22 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 23 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 24 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 25 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 26 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 27 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 28 | পেমেন্ট গেটওয়ে অ্যাডাপ্টার (bKash/Nagad/SSLCommerz) | PARTIALLY_IMPLEMENTED + BLOCKED_EXTERNAL_DEPENDENCY | `api/v1/endpoints/payments.py` (initiate + 5 HMAC ওয়েবহুক), `services/payment_service.py`, `tests/test_payment_webhooks.py`, `tests/test_production_webhook_secrets.py` | ইউনিফায়েড গেটওয়ে অ্যাডাপ্টার/কনফিগ API নেই; **লাইভ re-query verifier নেই** (F1 দেখুন); sandbox/live ক্রেডেনশিয়াল ছাড়া যাচাই অসম্ভব |
| 29 | — (নাম অজানা) | NOT_VERIFIED | — | মাস্টার প্রম্পটের এই নম্বরের নাম অডিটরকে দেওয়া হয়নি |
| 30 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 31 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 32 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 33 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 34 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 35 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 36 | বাংলা লোকালাইজেশন (bn/en) | PARTIALLY_IMPLEMENTED | মোবাইল `i18next`/`react-i18next` (EN/BN), `src/services/nlp_service.py` (Banglish) | **web-public-এ কোনো i18n লাইব্রেরি নেই** (`package.json`-এ next-intl/i18next নেই); namespaced bn/en স্ট্রিং API নেই |
| 37 | — (নাম অজানা) | NOT_VERIFIED | — | মাস্টার প্রম্পটের এই নম্বরের নাম অডিটরকে দেওয়া হয়নি |
| 38 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 39 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 40 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 41 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 42 | লোকাল এক্সপেরিয়েন্স মার্কেটপ্লেস | PARTIALLY_IMPLEMENTED | `api/v1/endpoints/local_commerce.py`, `api/v1/endpoints/marketplace.py`, `services/local_commerce_service.py`, `services/marketplace_service.py`, মাইগ্রেশন `20260616_verified_marketplace.sql` | আলাদা "লোকাল এক্সপেরিয়েন্স" বুকিং এন্ডপয়েন্ট/মডেল নেই; জেনেরিক মার্কেটপ্লেস/কমার্স আছে |
| 43 | — (নাম অজানা) | NOT_VERIFIED | — | মাস্টার প্রম্পটের এই নম্বরের নাম অডিটরকে দেওয়া হয়নি |
| 44 | — (নাম অজানা) | NOT_VERIFIED | — | উপরের মতো |
| 45 | ওয়েটলিস্ট (sold-out ইনভেন্টরির জন্য) | NOT_IMPLEMENTED | — | "Waitlist" শব্দটি শুধু মোবাইল `src/screens/TrainsScreen.tsx`-এ একটি UI স্ট্যাটাস স্ট্রিং হিসেবে আছে; ওয়েটলিস্ট এন্ডপয়েন্ট/মডেল নেই |

### টেবিলের সারসংক্ষেপ (নাম-জানা 21টি ফিচার)

- COMPLETE: **0টি** — একটিও ফিচার ব্যাকএন্ড+ফ্রন্টএন্ড+লাইভ-যাচাই সহ সম্পূর্ণ বলা যায় না।
- PARTIALLY_IMPLEMENTED: 14টি (1, 2, 3, 4, 5, 6, 9, 14, 17, 18, 20, 28, 36, 42)।
- NOT_IMPLEMENTED: 7টি (7, 8, 10, 11, 12, 13, 45)।
- NOT_VERIFIED (নাম অজানা): 24টি (15, 16, 19, 21–27, 29–35, 37–41, 43, 44)।
- BLOCKED_EXTERNAL_DEPENDENCY (আংশিকের সঙ্গে যুক্ত): 3, 28 (+ লাইভ ফ্লাইট/রেল/পেমেন্ট/এসএমএস — সব ফিচারেই প্রযোজ্য)।

> সতর্কতা: PARTIALLY_IMPLEMENTED মানে "প্রায় শেষ" নয় — যেমন ফিচার 9-এ অ্যাডমিন মডারেশন আছে কিন্তু কাস্টমার রিভিউ লেখার API-ই নেই; ফিচার 28-এ ওয়েবহুক আছে কিন্তু টাকার যাচাই (F1) নেই।

---

## 4. বেসে আগে থেকেই আছে (45-এর বাইরে, কিন্তু Phase 0/1/2/3-এর ভিত্তি)

- কোট → বুকিং → পেমেন্ট (ওয়েব), লেজার (double-entry, integer paisa), সাবস্ক্রিপশন/এনটাইটেলমেন্ট, KYC, টিকিট (Ed25519), নোটিফিকেশন আউটবক্স, AI ডিসকভারি/ট্রিপ প্ল্যানার, ইটিনেরারি মার্কেটপ্লেস + সাগা, হোটেল PMS + চ্যানেল ম্যানেজার, ফ্লাইট GDS, ট্রানজিট, রাইড, লোকাল কমার্স, পার্সোনালাইজেশন/ML, গ্রুপ escrow, করপোরেট গ্রুপ, এজেন্সি অ্যানালিটিক্স।
- এগুলোর অনেকগুলোই "আছে" — কিন্তু F1–F10-এর কারণে **টাকার ফ্লো এখনো নিরাপদ নয়**; তাই নতুন ফিচারের আগে Phase 0-র টাকার ফাঁক বন্ধ করা বাধ্যতামূলক।

---

## 5. Phase 0-তে আগে যা ঠিক করতে হবে (অগ্রাধিকার ক্রমে)

1. **F3 — মালিকের self-CONFIRM বন্ধ করো।** `transition_status`-এ CONFIRMED-এর জন্য আগে থেকে রেকর্ড করা verified `BookingPayment(completed)` + exact amount বাধ্যতামূলক করো; মালিক শুধু cancel করতে পারবে।
2. **F1 — ওয়েবহুক amount যাচাই।** `_execute_atomic_payment_confirmation`-এ `amount_paid` (paisa-তে রূপান্তর করে) `final_price`-এর সঙ্গে exact ম্যাচ বাধ্যতামূলক; না মিললে 409, বুকিং `payment_pending`-ই থাকবে।
3. **F4 — লিগ্যাসি `create_booking` মুছে ফেলো / কোট-বাধ্যতামূলক করো।** কোট ছাড়া `item.unit_price` ফলব্যাক পুরোপুরি সরাও; মোবাইল `bookingStore.ts`-কে কোট-ভিত্তিক ফ্লোতে বদলাও।
4. **F2+F5 — ওয়েবহুক idempotency claim-first করো।** প্রসেসিংয়ের আগেই `received` রো UNIQUE key-তে insert; কমিশন/লয়াল্টি/লেজার শুধু প্রথম কনফার্মেশনে; রিপ্লে early-return।
5. **F6+F7 — লেজার dedupe + UNIQUE।** `record_payment`-এ (booking, payment, direction) চেক + DB UNIQUE index; `Booking.idempotency_key`-এ UNIQUE।
6. **F8 — ডুপ্লিকেট confirmation-dispatch মুছে owner/admin/assigned-agency চেক যোগ করো।**
7. **F9 — প্রোডাকশন স্টার্টআপে 5টি webhook secret বাধ্যতামূলক করো** (খালি থাকলে violation)।
8. **F10 — redeem-এর মাঝখানের `db.commit()` সরাও;** মেয়াদ প্রতিবার `expires_at` থেকে পুনঃহিসাব করো।
9. **RLS মাইগ্রেশন** `20261206` টেবিলগুলোতে (`destinations` পাবলিক read, `discovery_wishlist_items`/`discovery_search_history` `auth.uid() = user_id`) + ক্রস-ইউজার নেগেটিভ টেস্ট।
10. **ডকুমেন্টের "GO" দাবি সরাও;** টেস্ট-সংখ্যার একটিই সত্য উৎস ঠিক করো (এই অডিটে টেস্ট রান হয়নি — স্টেজিংয়ে পুরো `pytest` + `pnpm build` + Playwright চালিয়ে সংখ্যা লেখো)।
11. **প্যাকেজ ম্যানেজার এক করো:** `apps/web-hotel/package-lock.json` সরাও বা pnpm-এ মাইগ্রেট করো; রুট ডকুমেন্টেশন `npm install` থেকে `pnpm install`-এ বদলাও।
12. **লাইভ যাচাইয়ের জন্য ক্রেডেনশিয়াল জোগাড় করো** (স্টেজিং Postgres, Supabase, bKash/Nagad/SSLCommerz sandbox, Amadeus, SMS/FCM) — এগুলো ছাড়া 3, 4, 28 ও সব লাইভ ফিচার BLOCKED-ই থাকবে; `LiveGatewayVerifier` ছাড়া পেমেন্টকে "যাচাইকৃত" বলা যাবে না।

> দ্রষ্টব্য: `~/workspace/travelagency-45/phase0/push/`-এ Phase 0-র ফিক্স ইতিমধ্যে স্টেজিং হিসেবে তৈরি হচ্ছে (F1–F10-এর প্যাচ, `20261218_phase0_foundation.sql`, 13টি টেস্ট)। এই অডিট সেই কাজের সঙ্গে ডাবল-কাজ এড়াতে উপরের তালিকাকে তার সঙ্গে মিলিয়ে নেওয়ার পরামর্শ দেয় — অডিট নিজে কোড বদলায়নি।

---

## 6. পড়া ডকুমেন্ট (প্রমাণের উৎস)

- `README.md`, `EXISTING_ARCHITECTURE_AUDIT.md`, `FEATURE_IMPLEMENTATION_PLAN.md`, `IMPLEMENTATION_PROGRESS.md`, `EXTERNAL_INTEGRATION_REQUIREMENTS.md`, `DATABASE_CHANGELOG.md` (আংশিক)
- `docs/PHASE_5_REMEDIATION_REPORT.md`, `docs/architecture/PHASE_0_1_INDEPENDENT_AUDIT.md`, `docs/architecture/PHASE_0_WORKTREE_RECONCILIATION.md`, `docs/architecture/MASTER_SYSTEM_MAP.md`, `docs/architecture/BOOKING_QUOTE_CONTRACT_STATUS.md`, `docs/architecture/PORTAL_AUTH_INTEGRATION_REPORT.md`, `docs/architecture/CTO_EXECUTIVE_REPORT.md`, `docs/architecture/PRODUCTION_READINESS_SCORECARD.md`, `docs/WEB_ARCHITECTURE.md`, `docs/FULL_SYSTEM_PRODUCTION_AUDIT_REPORT.md`, `docs/security/CHANNEL_MANAGER_SECURITY_VERIFICATION.md`, `docs/security/PHASE_0_EXECUTION_REPORT.md` (সার্চ-সূত্রে)
- কোড (সরাসরি পড়া): `backend/app/api/v1/router.py`, `endpoints/{bookings,payments,auth,group_trips,price_alerts,travel_intelligence,admin_corporate_groups,admin_reviews,subscription_lifecycle,storage,tickets,channel_manager,flight_gds,transit}.py`, `services/{booking_service,payment_service,ledger_service,flight_gds_service}.py`, `schemas/booking.py`, `core/{config,security}.py`, `api/deps.py`, `main.py`, `apps/web-public/src/lib/api.ts`, `apps/web-public/src/components/BookingModal.tsx`, `src/store/bookingStore.ts`, `apps/web-{admin,hotel,agency}/src/lib/authClient.ts` + context ফাইল, `supabase/migrations/20261206_*.sql`, `20261218_group_*.sql`, `20261207_booking_quotes_contract.sql` (সার্চ-সূত্রে), `package.json` (রুট + 4টি web অ্যাপ), `pnpm-workspace.yaml`, `.env.example`, `.gitignore`
- ফিচার নম্বর/নামের উৎস (বেস কমিটের বাইরে, শুধু নাম উদ্ধারে): `~/workspace/travelagency-45/phase1a|phase1b/push/**/Feature N` হেডার, `phase0/push/docs/implementation/MASTER_IMPLEMENTATION_PLAN.md`

## 7. খোলা প্রশ্ন (প্যারেন্ট এজেন্টের জন্য)

1. 45 ফিচারের মাস্টার প্রম্পটের পূর্ণ তালিকা (বিশেষত 15, 16, 19, 21–27, 29–35, 37–41, 43, 44) — নাম ছাড়া এগুলোর অডিট সম্পূর্ণ করা যায় না।
2. Phase 0-র F1–F10 ফিক্স কি `phase0/push/`-এর স্টেজিং কাজ দিয়েই করা হবে, নাকি আলাদা ব্রাঞ্চে?
3. লাইভ যাচাইয়ের ক্রেডেনশিয়াল (স্টেজিং DB, গেটওয়ে sandbox, Amadeus) কে দেবে, কবে?
