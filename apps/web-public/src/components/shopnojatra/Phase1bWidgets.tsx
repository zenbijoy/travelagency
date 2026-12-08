/**
 * Phase 1b public widgets (features 8, 10, 11, 12, 13, 14, 45) for web-public.
 *
 * Rules baked into the UI:
 * - Sample virtual-tour media (is_sample) always shows a "নমুনা" badge.
 * - Accessibility facts show "যাচাইকৃত" only when verification_status is
 *   'verified'; anything else is shown as "অযাচাইকৃত".
 * - Emergency numbers are shown only from the verified contacts API; when
 *   verified=false the widget says so instead of showing a number.
 * - The voice assistant is ShopnoJatra's travel voice assistant — it is
 *   never branded "Muse", and sensitive actions need user approval.
 */
"use client";

import React, { useEffect, useState } from "react";
import { customApiClient } from "../../lib/api";
import {
  fetchAccessibility,
  fetchBundles,
  fetchEmergencyContacts,
  fetchLiveFlashSales,
  fetchVirtualTours,
  formatPaisa,
  joinWaitlist,
  sendVoiceCommand,
  type AccessibilityProfile,
  type EmergencyContact,
  type FlashSale,
  type TravelBundle,
  type VirtualTourMediaItem,
} from "@shopnojatra/api-client/phase1b";

/* ------------------------------------------------------------------ F8 */
export function VirtualTourViewer({
  entityType,
  entityId,
  entityName,
}: {
  entityType: string;
  entityId?: string;
  entityName: string;
}) {
  const [items, setItems] = useState<VirtualTourMediaItem[]>([]);
  const [active, setActive] = useState<VirtualTourMediaItem | null>(null);

  useEffect(() => {
    fetchVirtualTours(customApiClient, entityType, entityId)
      .then((rows) => {
        setItems(rows);
        setActive(rows[0] ?? null);
      })
      .catch(() => setItems([]));
  }, [entityType, entityId]);

  if (items.length === 0) return null;
  return (
    <section aria-label={`ভার্চুয়াল ট্যুর — ${entityName}`} className="rounded-2xl border p-4">
      <h3 className="text-lg font-bold">ভার্চুয়াল ট্যুর — {entityName}</h3>
      {active && (
        <div className="relative mt-3 aspect-video w-full overflow-hidden rounded-xl bg-slate-100">
          {active.media_type === "video" ? (
            <video src={active.cdn_url} controls poster={active.thumbnail_url ?? undefined} className="h-full w-full object-cover" />
          ) : (
            // 360 panos render as a plain image until a pano viewer is wired in.
            // eslint-disable-next-line @next/next/no-img-element
            <img src={active.thumbnail_url || active.cdn_url} alt={active.title_bn || active.title_en || entityName} className="h-full w-full object-cover" />
          )}
          {active.is_sample && (
            <span className="absolute left-3 top-3 rounded-lg bg-amber-500 px-2.5 py-1 text-xs font-bold text-white">
              নমুনা — আসল ছবি/ভিডিও নয়
            </span>
          )}
          {active.media_type === "pano_360" && (
            <span className="absolute right-3 top-3 rounded-lg bg-slate-900/70 px-2 py-1 text-xs font-semibold text-white">৩৬০°</span>
          )}
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {items.map((item) => (
          <button
            key={item.id}
            onClick={() => setActive(item)}
            className={`rounded-lg border px-3 py-1.5 text-sm ${active?.id === item.id ? "border-gold-500 font-bold" : ""}`}
          >
            {item.title_bn || item.title_en || item.media_type}
            {item.is_sample ? " (নমুনা)" : ""}
          </button>
        ))}
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ F10 */
export function SosButton({ countryCode = "BD" }: { countryCode?: string }) {
  const [contacts, setContacts] = useState<EmergencyContact[]>([]);
  const [verified, setVerified] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    fetchEmergencyContacts(customApiClient, countryCode)
      .then((r) => {
        setVerified(r.verified);
        setContacts(r.contacts);
      })
      .catch(() => setVerified(false));
  }, [countryCode]);

  return (
    <div>
      <button
        onClick={() => setOpen(true)}
        className="rounded-full bg-red-600 px-5 py-2.5 font-bold text-white shadow-lg"
        aria-label="জরুরি SOS"
      >
        🆘 জরুরি SOS
      </button>
      {open && (
        <div role="dialog" aria-label="জরুরি সহায়তা" className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 dark:bg-slate-900">
            <h3 className="text-lg font-bold">জরুরি সহায়তা</h3>
            {!verified ? (
              <p className="mt-3 text-sm">
                এই দেশের জন্য আমাদের কাছে যাচাইকৃত জরুরি নম্বর নেই। অনুগ্রহ করে স্থানীয় কর্তৃপক্ষের সঙ্গে সরাসরি যোগাযোগ করুন।
              </p>
            ) : (
              <ul className="mt-3 space-y-2">
                {contacts.map((c) => (
                  <li key={`${c.service}-${c.number}`} className="flex items-center justify-between rounded-lg border p-3">
                    <span>
                      <span className="block text-sm font-semibold">{c.service}</span>
                      <span className="block text-xs text-slate-500">যাচাই: {c.verified_at} · {c.source_name}</span>
                    </span>
                    <a href={`tel:${c.number.replace(/[^0-9+]/g, "")}`} className="rounded-lg bg-red-600 px-4 py-2 font-bold text-white">
                      {c.number}
                    </a>
                  </li>
                ))}
              </ul>
            )}
            <button onClick={() => setOpen(false)} className="mt-4 w-full rounded-lg border py-2">বন্ধ করুন</button>
          </div>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ F11 */
export function VoiceAssistantPanel() {
  const [text, setText] = useState("");
  const [reply, setReply] = useState<string | null>(null);
  const [needsApproval, setNeedsApproval] = useState(false);
  const [busy, setBusy] = useState(false);

  async function send() {
    if (!text.trim()) return;
    setBusy(true);
    try {
      const session = await sendVoiceCommand(customApiClient, text.trim(), "bn");
      setReply(session.response_text_bn || session.response_text_en || "");
      setNeedsApproval(session.requires_approval && session.approval_status === "pending_approval");
    } catch {
      setReply("দুঃখিত, ভয়েস সহকারী এখন কাজ করছে না। পরে আবার চেষ্টা করুন।");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label="বাংলা ভয়েস সহকারী" className="rounded-2xl border p-4">
      <h3 className="text-lg font-bold">বাংলা ভয়েস সহকারী</h3>
      <p className="text-sm text-slate-500">ফ্লাইট, হোটেল বা ট্যুর খুঁজতে বাংলায় লিখুন — যেমন “ঢাকা থেকে কক্সবাজার ফ্লাইট”।</p>
      <div className="mt-3 flex gap-2">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && send()}
          placeholder="এখানে লিখুন…"
          className="flex-1 rounded-lg border px-3 py-2"
          aria-label="ভয়েস কমান্ড লিখুন"
        />
        <button onClick={send} disabled={busy} className="rounded-lg bg-navy-900 px-4 py-2 font-bold text-white disabled:opacity-50">
          {busy ? "শুনছি…" : "পাঠান"}
        </button>
      </div>
      {reply && <p className="mt-3 rounded-lg bg-slate-100 p-3 text-sm dark:bg-slate-800">{reply}</p>}
      {needsApproval && (
        <p className="mt-2 text-sm font-semibold text-amber-600">
          এই কাজটি করতে আপনার অনুমোদন লাগবে — অনুমোদন ছাড়া বুকিং/পেমেন্ট করা হবে না।
        </p>
      )}
    </section>
  );
}

/* ------------------------------------------------------------------ F12 */
export function AccessibilityBadges({ profile }: { profile: AccessibilityProfile }) {
  const verified = profile.verification_status === "verified";
  const items: Array<[boolean, string]> = [
    [profile.wheelchair_accessible, "হুইলচেয়ার উপযোগী"],
    [profile.step_free_entry, "ধাপমুক্ত প্রবেশ"],
    [profile.accessible_bathroom, "উপযোগী বাথরুম"],
    [profile.child_friendly, "শিশুবান্ধব"],
    [profile.elderly_friendly, "বয়স্কবান্ধব"],
  ];
  return (
    <div className="flex flex-wrap items-center gap-2">
      {items
        .filter(([on]) => on)
        .map(([, label]) => (
          <span key={label} className="rounded-full border px-2.5 py-1 text-xs font-semibold">
            {label}
          </span>
        ))}
      <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${verified ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>
        {verified ? "যাচাইকৃত" : "অযাচাইকৃত তথ্য"}
      </span>
    </div>
  );
}

export function AccessibilityList({ entityType }: { entityType: string }) {
  const [profiles, setProfiles] = useState<AccessibilityProfile[]>([]);
  useEffect(() => {
    fetchAccessibility(customApiClient, { entity_type: entityType })
      .then(setProfiles)
      .catch(() => setProfiles([]));
  }, [entityType]);
  if (profiles.length === 0) return null;
  return (
    <div className="space-y-3">
      {profiles.map((p) => (
        <div key={p.id} className="rounded-xl border p-3">
          <p className="font-semibold">{p.entity_name}</p>
          <AccessibilityBadges profile={p} />
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------- F13 + F14 */
export function BundleCard({ bundle }: { bundle: TravelBundle }) {
  return (
    <article className="rounded-2xl border p-5 shadow-sm">
      <h3 className="text-lg font-bold">{bundle.name_bn}</h3>
      {bundle.name_en && <p className="text-sm text-slate-500">{bundle.name_en}</p>}
      <ul className="mt-2 list-disc pl-5 text-sm">
        {bundle.components.map((c, i) => (
          <li key={i}>
            {c.label} — {formatPaisa(c.price_paisa, "bn")}
          </li>
        ))}
      </ul>
      <p className="mt-3">
        <span className="text-slate-500 line-through">{formatPaisa(bundle.base_price_paisa, "bn")}</span>{" "}
        <span className="text-xl font-bold">{formatPaisa(bundle.final_price_paisa, "bn")}</span>
      </p>
      <button disabled={!bundle.bookable} className="mt-3 w-full rounded-lg bg-gold-500 py-2 font-bold disabled:opacity-50">
        {bundle.bookable ? "বান্ডেল বুক করুন" : "উপলভ্য নয়"}
      </button>
    </article>
  );
}

export function FlashSaleBanner() {
  const [sales, setSales] = useState<FlashSale[]>([]);
  useEffect(() => {
    fetchLiveFlashSales(customApiClient).then(setSales).catch(() => setSales([]));
  }, []);
  if (sales.length === 0) return null;
  return (
    <section aria-label="ফ্ল্যাশ সেল" className="space-y-3">
      {sales.map((s) => (
        <div key={s.id} className="rounded-2xl border border-red-200 bg-red-50 p-4 dark:bg-red-950/30">
          <p className="font-bold text-red-700">⚡ ফ্ল্যাশ সেল: {s.name_bn} — {s.discount_pct}% ছাড়</p>
          <p className="text-sm">
            {s.entity_name}: <span className="line-through">{formatPaisa(s.original_price_paisa, "bn")}</span>{" "}
            <span className="font-bold">{formatPaisa(s.sale_price_paisa, "bn")}</span>
            {s.remaining !== null && <span> · বাকি {s.remaining}টি</span>}
          </p>
        </div>
      ))}
    </section>
  );
}

export function BundleList() {
  const [bundles, setBundles] = useState<TravelBundle[]>([]);
  useEffect(() => {
    fetchBundles(customApiClient).then(setBundles).catch(() => setBundles([]));
  }, []);
  if (bundles.length === 0) return null;
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {bundles.map((b) => (
        <BundleCard key={b.id} bundle={b} />
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ F45 */
export function WaitlistForm({
  entityType,
  entityId,
  entityName,
}: {
  entityType: string;
  entityId?: string;
  entityName: string;
}) {
  const [email, setEmail] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    try {
      await joinWaitlist(customApiClient, { entity_type: entityType, entity_id: entityId, entity_name: entityName, email });
      setDone(true);
    } catch {
      setError("ওয়েটলিস্টে যোগ করা যায়নি — পরে আবার চেষ্টা করুন।");
    }
  }

  if (done) return <p className="rounded-lg bg-emerald-50 p-3 text-sm font-semibold text-emerald-800">আপনি ওয়েটলিস্টে আছেন — আসন খালি হলে জানানো হবে।</p>;
  return (
    <div className="rounded-2xl border p-4">
      <p className="font-bold">সোল্ড আউট? ওয়েটলিস্টে যোগ দিন</p>
      <div className="mt-2 flex gap-2">
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="ইমেইল"
          className="flex-1 rounded-lg border px-3 py-2"
          aria-label="ইমেইল"
        />
        <button onClick={submit} className="rounded-lg bg-navy-900 px-4 py-2 font-bold text-white">
          যোগ দিন
        </button>
      </div>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
    </div>
  );
}
