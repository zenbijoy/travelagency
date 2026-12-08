# ShopnoJatra — Master Implementation Plan (DRAFT, Phase 0)

> খসড়া — Phase 0 (প্রোডাকশন ফাউন্ডেশন) শেষে লেখা। Phase 1+ অংশগুলো
> পরিকল্পনা মাত্র; কোড বা দাবি নয়। প্রতিটি ফিচার "কাজ করছে" বলার আগে
> তার নিজের টেস্ট + লাইভ যাচাই লাগবে।
>
> ভিত্তি: `zenbijoy/travelagency`, ব্রাঞ্চ
> `feature/group-corporate-and-analytics`, কমিট
> `376bfb1417e9e84fcadb6835c98e2d04fce3e3cc` (main ছোঁয়া হয়নি)।
> Phase 0 কোড শুধু স্টেজিংয়ে: `travelagency-45/phase0/push/` (রিপো-আপেক্ষিক পথ)।

## Phase 0 — যা ছিল, যা পাওয়া গেছে, যা ঠিক হলো

### অডিট সারাংশ (বেস কমিটে যাচাই করা)
অনেক ফাউন্ডেশন আগেই ছিল — দাবি নয়, কোড পড়ে যাচাই করা:
- **কোট (quote) চুক্তি**: `POST /bookings/quotes` সার্ভার-সাইড ক্যাটালগ দাম
  থেকে integer paisa-তে হিসাব করে, 15 মিনিট মেয়াদ, `FOR UPDATE` লক দিয়ে
  single-use redeem, মেয়াদোত্তীর্ণ কোটে 410। টেস্ট
  `test_booking_quote_contract.py`-তে কভার করা।
- **টেন্যান্ট আইসোলেশন**: `X-Tenant-Id` হেডার কখনো অন্ধভাবে বিশ্বাস করা
  হয় না — `TenantService.resolve_tenant_context` মেম্বারশিপ যাচাই করে;
  বুকিং/কোটে `tenant_id` সার্ভার-রিসলভড। RLS: `bookings`,
  `booking_quotes`, `booking_payments`, `ledger_entries`,
  `payment_webhook_logs`-এ ENABLE আছে (আগের হার্ডেনিং মাইগ্রেশনগুলোতে)।
- **RBAC**: `get_current_user` রোল JWT ক্লেইম থেকে নয়, DB
  (`admin_users`, এজেন্সি/হোটেল অ্যাসোসিয়েশন, টেন্যান্ট মেম্বারশিপ)
  থেকে রিসলভ করে। `/api/v1/auth/me` আছে এবং `CurrentUser` ফেরত দেয়।
- **সিক্রেট**: `config.py`-তে কোনো হার্ডকোডড ফলব্যাক সিক্রেট নেই
  (সব `""` ডিফল্ট); প্রোডাকশনে `validate_production_security`
  (model validator) দুর্বল/placeholder সিক্রেটে স্টার্টআপ আটকায়;
  HMAC যাচাইয়ে সিক্রেট খালি থাকলে `False` ফেরে (fail-closed)।
- **submitBooking (ওয়েব)**: 501 নয় — `apps/web-public/src/lib/api.ts`-এর
  `submitBooking` কোট ছাড়া 400 ছোড়ে, কোট থাকলে
  `POST /api/v1/bookings` ডাকে। মোবাইল `src/store/bookingStore.ts`-এর
  `submitBooking` এখনো ক্লায়েন্ট-হিসাব `unitPrice/totalPrice` পাঠায় —
  সার্ভার redeem-পথে তা উপেক্ষা করে, কিন্তু স্টোরটি Phase 1-এ কোট-ভিত্তিক
  ফ্লোতে বদলাতে হবে (নিচে দেখুন)।

### Phase 0-তে পাওয়া আসল ফাঁক (সবগুলো কোড পড়ে নিশ্চিত)
| # | ফাঁক | গুরুত্ব | ঠিক হলো |
|---|------|--------|---------|
| F1 | `PaymentService._execute_atomic_payment_confirmation` `amount_paid` প্যারামিটার নিয়ে **কখনো যাচাই করত না** — 1 টাকার কলব্যাক 10,000 টাকার বুকিং কনফার্ম করতে পারত | Critical | হ্যাঁ — exact paisa ম্যাচ বাধ্যতামূলক, না মিললে 409, বুকিং `payment_pending`-ই থাকে |
| F2 | রিপ্লে/ডুপ্লিকেট ওয়েবহুকে **কমিশন + লয়াল্টি পয়েন্ট আবার** দেওয়া হতো (গার্ডের বাইরে ছিল); `AgencyCommission.transaction_reference` UNIQUE হওয়ায় কমিশন দ্বিতীয়বারে 500-এরর হতো | High | হ্যাঁ — কমিশন/লয়াল্টি/লেজার শুধু প্রথম কনফার্মেশনে; রিপ্লে early-return |
| F3 | `PATCH /bookings/{id}/status`-এ **বুকিং মালিক নিজেই CONFIRMED** করতে পারত — যেকোনো `payment_transaction_id` দিলেই `BookingPayment(completed)` বানিয়ে দেওয়া হতো, পেমেন্ট যাচাই ছাড়া | Critical | হ্যাঁ — মালিক শুধু cancel করতে পারে; CONFIRMED-এ আগে থেকে রেকর্ড করা verified completed পেমেন্ট + exact amount লাগে |
| F4 | লিগ্যাসি `BookingService.create_booking` (কোট ছাড়া) **ক্লায়েন্টের `item.unit_price`** থেকে দাম নিত (tour/package ফলব্যাক + অন্যান্য টাইপ); খালি আইটেমে শূন্য-টাকার বুকিংও হতো | High | হ্যাঁ — দুটি ক্লায়েন্ট-দাম ফলব্যাকই মোছা; কোট ছাড়া পথ এখন শুধু ক্যাটালগ দামে (হোটেল/ফ্লাইট), আইটেম না থাকলে বা সাবটোটাল শূন্য হলে 400; HTTP এন্ডপয়েন্টে কোট বাধ্যতামূলকই আছে |
| F5 | ওয়েবহুক আইডেমপোটেন্সি ছিল check-then-insert — কনকারেন্ট ডেলিভারি দুটোই চেক পেরিয়ে যেত; "processed" লগ লেখা হতো কনফার্মেশন **কমিটের পরে** | High | হ্যাঁ — claim-first: প্রসেসিংয়ের আগেই `received` রো UNIQUE key-তে insert; ডুপ্লিকেট/ইন-ফ্লাইট/ব্যর্থতার আলাদা হ্যান্ডলিং |
| F6 | `LedgerService.record_payment`-এ কোনো dedupe ছিল না — একই (booking, payment) বারবার ডাকলে নতুন transaction_group-এ আবার এন্ট্রি | High | হ্যাঁ — (booking, payment, direction) চেক + DB UNIQUE index |
| F7 | `record_payment`/`release_to_agency`-তে DB-তে কোনো UNIQUE ব্যাকস্টপ ছিল না; `Booking.idempotency_key`-এও UNIQUE ছিল না | Medium | হ্যাঁ — মাইগ্রেশন `20261218_phase0_foundation.sql` |
| F8 | `POST /{id}/confirmation-dispatch` রুট **দুবার** ডিফাইন করা ছিল (দ্বিতীয়টি প্রথমটিকে ছায়া দিত) এবং **কোনো ownership চেক ছিল না** — যেকোনো লগইন করা ইউজার যেকোনো বুকিংয়ের SMS/পুশ পাঠাতে পারত | High | হ্যাঁ — ডুপ্লিকেট রুট মোছা; owner/admin/assigned agency চেক |
| F9 | প্রোডাকশনে webhook secret **না থাকলে চুপচাপ স্কিপ** হতো — সার্ভার চালু হতো, প্রথম আসল পেমেন্টে ধরা পড়ত | Medium | হ্যাঁ — প্রোডাকশনে 5টি webhook secret-ই বাধ্যতামূলক |
| F10 | কোট মেয়াদোত্তীর্ণ হলে redeem-এর মাঝখানে `db.commit()` হতো — ট্রানজাকশন অ্যাটমিসিটি ভাঙা | Medium | হ্যাঁ — মাঝখানের commit সরানো; মেয়াদ প্রতিবার `expires_at` থেকে পুনঃহিসাব |

### Phase 0 ডেলিভারেবল (স্টেজিং, রিপো-আপেক্ষিক পথ)
- `backend/app/services/pricing.py` (নতুন) — integer-paisa প্রাইসিং ইঞ্জিন:
  `to_paisa` / `compute_quote_totals` / `verify_paid_amount_paisa`।
- `backend/app/services/payment_verification.py` (নতুন) — গেটওয়ে
  re-query-র `GatewayVerifier` প্রোটোকল + `FakeGatewayVerifier` (টেস্ট)
  + `LiveGatewayVerifier` (BLOCKED — নিচে দেখুন)।
- `backend/app/services/booking_service.py` — F4, F10, F3 (সার্ভিস অংশ),
  idempotency-race হ্যান্ডলিং।
- `backend/app/services/payment_service.py` — F1, F2, F5, verifier হুক।
- `backend/app/services/ledger_service.py` — F6 + release-race গার্ড।
- `backend/app/models/booking.py` — F7 (UNIQUE কনস্ট্রেইন্ট)।
- `backend/app/repositories/payment_repository.py` — `claim_webhook_log`,
  `update_webhook_log_status`।
- `backend/app/api/v1/endpoints/bookings.py` — F3 (এন্ডপয়েন্ট অংশ), F8।
- `backend/app/core/config.py` — F9।
- `supabase/migrations/20261218_phase0_foundation.sql` — F7-র DB অংশ।
- `backend/tests/test_phase0_foundation.py` — 13টি টেস্ট (নিচে ফল)।
- এই ফাইল — মাস্টার প্ল্যানের খসড়া।

### Phase 0 টেস্ট ফল (লোকাল, SQLite, লাইভ DB/গেটওয়ে ছাড়া)
`test_phase0_foundation.py`: **14 passed**।
রিগ্রেশন (ফাইনাল স্টেজিংয়ে পূর্ণ স্যুট, `/tmp/phase0test`-এ চালানো):
**382 passed, 0 failed** (29 warnings — আগের থেকেই থাকা
RuntimeWarning, নতুন কোডের নয়)। এর মধ্যে নতুন
`test_phase0_foundation.py`-র 14টি টেস্ট আছে। তুলনা: একই স্যুট
Phase 0-র আগে 378 পাস + 3 ফেল ছিল (ফেলগুলো পুরনো "ভুয়া TXN দিয়ে
কনফার্ম" টেস্ট); সেগুলো নিরাপদ ফ্লোতে বদলানো হয়েছে।
ইচ্ছাকৃত ব্রেকিং চেঞ্জ + আপডেট করা টেস্ট (স্টেজিংয়ে পূর্ণ ফাইল আছে):
- `tests/test_booking_concurrency.py` — মালিকের ভুয়া-TXN কনফার্ম এখন
  403 আশা করে; কনফার্ম হয় exact-amount bKash ওয়েবহুক দিয়ে।
- `tests/test_notifications_automations.py` — TOUR বুকিং এখন আসল
  Itinerary (8000 BDT) থেকে দাম পায়; b2 কনফার্মের আগে verified
  completed পেমেন্ট সিড করা হয়।
- `tests/test_notifications_events_outbox.py` — কনফার্মের আগে verified
  completed পেমেন্ট সিড করা হয়।
সতর্কতা: SQLite-তে `FOR UPDATE` ও Postgres-স্পেসিফিক ইনডেক্স যাচাই হয়
না; মাইগ্রেশনটি আসল Postgres-এ (স্টেজিং DB) লাগিয়ে duplicate-check
কোয়েরিগুলো চালাতে হবে — মাইগ্রেশন ফাইলের শেষে কোয়েরিগুলো দেওয়া আছে।

### BLOCKED — বাইরের ক্রেডেনশিয়াল ছাড়া যা করা যায়নি (কাজ করছে বলে দাবি করা হয়নি)
| বিষয় | কেন BLOCKED | যা বানানো হয়েছে |
|------|------------|----------------|
| লাইভ গেটওয়ে re-query (bKash execute/query, Nagad verify, SSLCommerz validation, Stripe PaymentIntent retrieve, Rocket) | কোনো প্রোভাইডার sandbox/live ক্রেডেনশিয়াল, মার্চেন্ট অ্যাকাউন্ট বা API ডক-অ্যাক্সেস দেওয়া হয়নি | `GatewayVerifier` প্রোটোকল + `PaymentService.set_gateway_verifier()` হুক + `FakeGatewayVerifier` (টেস্ট) + `LiveGatewayVerifier` (সব কলে `GatewayVerificationBlocked` ছোড়ে — সাফল্য ভান করে না) |
| আসল গেটওয়ে দিয়ে end-to-end পেমেন্ট (টাকা আসলেই মুভ করেছে কি না) | উপরের কারণেই | HMAC + exact-amount চেক (ক্রেডেনশিয়াল ছাড়া করা যায়) চালু; লাইভ re-query ছাড়া কনফার্মেশনকে "গেটওয়েতে যাচাইকৃত" বলা যাবে না — রেসিডুয়াল রিস্ক হিসেবে ডকুমেন্ট করা |
| আসল Postgres-এ মাইগ্রেশন প্রয়োগ + duplicate-check | লাইভ/স্টেজিং DB অ্যাক্সেস নেই | মাইগ্রেশন SQL + হাতে চালানোর duplicate-check কোয়েরি |
| Supabase প্রোডাকশন RLS পলিসি লাইভ যাচাই | প্রোডাকশন Supabase অ্যাক্সেস নেই | RLS ENABLE-র কোড-লেভেল যাচাই + `test_booking_events_rls.py` / `test_tenant_isolation.py` বিদ্যমান টেস্টের উপর নির্ভর |
| SMS/পুশ গেটওয়ে (Grameenphone/Banglalink/FCM) লাইভ যাচাই | ক্রেডেনশিয়াল নেই | ডিসপ্যাচ এন্ডপয়েন্টের authz ঠিক করা; ডেলিভারি নিজে মক/আনটেস্টেড |

### প্রি-ডিপ্লয় চেকলিস্ট (মার্জের আগে)
1. স্টেজিং Postgres-এ `20261218_phase0_foundation.sql` লাগানো + ফাইলের
   শেষের 4টি duplicate-check কোয়েরি (ডুপ্লিকেট থাকলে মাইগ্রেশন ফেল
   করবে — আগে ডেটা পরিষ্কার করতে হবে)।
2. `ENVIRONMENT=production` দিয়ে বুট করে দেখা: webhook secret না
   থাকলে স্টার্টআপ ফেল করে কি না (F9)।
3. গেটওয়ে ক্রেডেনশিয়াল পেলে: `LiveGatewayVerifier`-এর বদলে আসল
   ক্লায়েন্ট বানিয়ে `set_gateway_verifier()`-এ বসানো + sandbox-এ
   amount-mismatch ও replay টেস্ট।
4. `transition_status` ব্রেকিং চেঞ্জ: অ্যাডমিন/ক্যাশ পেমেন্ট ফ্লো যারা
   `payment_transaction_id` দিয়ে CONFIRMED করত, তাদের আগে verified
   `BookingPayment(completed)` রেকর্ড করতে হবে — ম্যানুয়াল পেমেন্ট
   রেকর্ডের এন্ডপয়েন্ট Phase 1-এ ডিজাইন করতে হবে।

## Phase 1 — কাস্টমার ফিচার (পরিকল্পনা, কোড নয়)
মাস্টার প্রম্পটের 45 ফিচারের মধ্যে কাস্টমার-মুখী অংশ (ফিচার 1–12-এর
দিকনির্দেশনা)। প্রতিটি ফিচারের জন্য: API চুক্তি → সার্ভিস → মাইগ্রেশন →
টেস্ট — Phase 0-র নিয়ম মেনে (সার্ভার-সাইড দাম, কোট, idempotency)।
1. হোম/ডিসকভারি, সার্চ (ফ্লাইট/হোটেল/ট্যুর) — বিদ্যমান `discovery`
   সার্ভিসের উপর; মক ইনভেন্টরি নয়, ক্যাটালগ/ GDS থেকে।
2. কোট → বুকিং → পেমেন্ট ফ্লো — Phase 0-র উপর তৈরি (মোবাইল
   `bookingStore.ts` কোট-ভিত্তিক ফ্লোতে বদলানো বাধ্যতামূলক)।
3. বুকিং ম্যানেজমেন্ট (দেখা/বাতিল/পরিবর্তন) — স্টেট মেশিন মেনে।
4. পেমেন্ট মেথড (bKash/Nagad/Rocket/Stripe/Card) — লাইভ verifier
   চালু হওয়ার পরেই "সম্পূর্ণ" বলা যাবে।
5. টিকিট/ভাউচার PDF, নোটিফিকেশন — বিদ্যমান আউটবক্স প্যাটার্নে।
6. রিভিউ/রেটিং, প্রোফাইল/KYC, লয়াল্টি — বিদ্যমান মডিউলের উপর।
7. গ্রুপ/করপোরেট বুকিং — `feature/group-corporate-and-analytics`-এ
   যোগ করা কোডের উপর (ইতিমধ্যে মার্জড বেসে আছে)।
8. প্রাইস অ্যালার্ট, পার্সোনালাইজেশন — বিদ্যমান সার্ভিস যাচাই করে।

## Phase 2 — এজেন্সি / হোটেল / অ্যাডমিন পোর্টাল (পরিকল্পনা)
- এজেন্সি ড্যাশবোর্ড + অ্যানালিটিক্স (বেসে যোগ করা হয়েছে — যাচাই বাকি)।
- হোটেল PMS / চ্যানেল ম্যানেজার — ইনভেন্টরি লক Phase 0-র নিয়মে।
- অ্যাডমিন: রিফান্ড/ম্যানুয়াল পেমেন্ট রেকর্ড (Phase 0-র ব্রেকিং চেঞ্জের
  পরিপূরক), কমিশন/পেআউট, ফ্রড রিভিউ, সাপোর্ট।

## Phase 3 — প্ল্যাটফর্ম (পরিকল্পনা)
- সাবস্ক্রিপশন/এনটাইটেলমেন্ট, GDS/ট্রানজিট লাইভ ইন্টিগ্রেশন,
  অবজারভেবিলিটি/SRE, ব্যাকআপ/DR — প্রতিটির লাইভ যাচাই আলাদা করে
  BLOCKED তালিকায় যাবে যতক্ষণ ক্রেডেনশিয়াল না আসে।

## নিয়ম (সব ফেজের জন্য)
- ক্লায়েন্টের দেওয়া দাম কখনো বিশ্বাস নয়; টাকা integer paisa-তে।
- পেমেন্ট কনফার্ম = HMAC + exact amount + (ক্রেডেনশিয়াল থাকলে) লাইভ re-query।
- Idempotency + state machine ছাড়া কোনো মিউটেটিং এন্ডপয়েন্ট নয়।
- যা লাইভ যাচাই হয়নি, তা BLOCKED লিখতে হবে — "কাজ করছে" বলা যাবে না।
- Muse নামে কোনো কাস্টমার চ্যাটবট বানানো যাবে না।
