"use client";

import { useState } from "react";
import { formatPaisaBDT, phase1aClient, type PackingList, type PriceForecast } from "../../lib/phase1a";

export function TripToolsClient() {
  const [origin, setOrigin] = useState("DAC");
  const [destination, setDestination] = useState("CXB");
  const [travelDate, setTravelDate] = useState("2026-12-20");
  const [price, setPrice] = useState("5200");
  const [forecast, setForecast] = useState<PriceForecast | null>(null);
  const [packing, setPacking] = useState<PackingList | null>(null);
  const [providerNote, setProviderNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function loadForecast() {
    setLoading(true);
    setError(null);
    try {
      const routeKey = `flight:${origin.trim().toUpperCase()}-${destination.trim().toUpperCase()}`;
      setForecast(
        await phase1aClient.getPriceForecast(routeKey, travelDate, Math.round(parseFloat(price || "0") * 100)),
      );
    } catch {
      setError("পূর্বাভাস আনা যায়নি। সাইন ইন করে আবার চেষ্টা করুন।");
    } finally {
      setLoading(false);
    }
  }

  async function loadPacking() {
    setLoading(true);
    setError(null);
    try {
      setPacking(
        await phase1aClient.generatePackingList({
          destination: destination.trim() || "Sajek",
          start_date: travelDate,
          end_date: travelDate,
          use_forecast: false,
        }),
      );
    } catch {
      setError("প্যাকিং তালিকা তৈরি হয়নি। সাইন ইন করে আবার চেষ্টা করুন।");
    } finally {
      setLoading(false);
    }
  }

  async function checkProvider() {
    const s = await phase1aClient.getLiveProviderStatus();
    setProviderNote(
      s.configured
        ? "লাইভ প্রোভাইডার যুক্ত আছে।"
        : `লাইভ প্রোভাইডার: BLOCKED — ${s.reason}`,
    );
  }

  return (
    <div className="grid gap-6 md:grid-cols-2">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-xl font-bold">দামের পূর্বাভাস</h2>
        <label className="mt-4 block text-sm font-semibold">যাত্রা শুরু</label>
        <input className="mt-1 w-full rounded-lg border px-3 py-2" value={origin} onChange={(e) => setOrigin(e.target.value)} />
        <label className="mt-3 block text-sm font-semibold">গন্তব্য</label>
        <input className="mt-1 w-full rounded-lg border px-3 py-2" value={destination} onChange={(e) => setDestination(e.target.value)} />
        <label className="mt-3 block text-sm font-semibold">তারিখ</label>
        <input className="mt-1 w-full rounded-lg border px-3 py-2" value={travelDate} onChange={(e) => setTravelDate(e.target.value)} />
        <label className="mt-3 block text-sm font-semibold">বর্তমান ভাড়া (টাকা)</label>
        <input className="mt-1 w-full rounded-lg border px-3 py-2" value={price} onChange={(e) => setPrice(e.target.value)} />
        <button onClick={loadForecast} disabled={loading} className="mt-4 rounded-lg bg-blue-600 px-4 py-2 font-bold text-white">
          পূর্বাভাস দেখুন
        </button>
        {error ? <p className="mt-3 text-sm text-red-600">{error}</p> : null}
        {forecast ? (
          <div className="mt-4 text-sm">
            <p><strong>আনুমানিক ভাড়া:</strong> {formatPaisaBDT(forecast.estimated_price_paisa)}</p>
            <p><strong>সম্ভাব্য সীমা:</strong> {formatPaisaBDT(forecast.lower_bound_paisa)} – {formatPaisaBDT(forecast.upper_bound_paisa)}</p>
            <p><strong>৭ দিনের গড়:</strong> {formatPaisaBDT(forecast.moving_average_paisa)}</p>
            <p className="mt-2 rounded-lg bg-amber-50 p-2 text-xs text-amber-800">{forecast.disclaimer}</p>
          </div>
        ) : null}
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-xl font-bold">প্যাকিং তালিকা ও লাইভ স্ট্যাটাস</h2>
        <button onClick={loadPacking} disabled={loading} className="mt-4 rounded-lg bg-blue-600 px-4 py-2 font-bold text-white">
          প্যাকিং তালিকা তৈরি করুন
        </button>
        <button onClick={checkProvider} className="ml-2 mt-4 rounded-lg border px-4 py-2 font-bold">
          প্রোভাইডার স্ট্যাটাস
        </button>
        {providerNote ? <p className="mt-3 rounded-lg bg-amber-50 p-2 text-sm text-amber-800">{providerNote}</p> : null}
        {packing ? (
          <div className="mt-4 text-sm">
            <p>
              <strong>উৎস:</strong>{" "}
              {packing.source_kind === "forecast" ? "লাইভ পূর্বাভাস" : "জলবায়ু baseline (মাসিক গড়)"}
              {packing.forecast_status === "blocked_no_provider" ? " — পূর্বাভাস BLOCKED।" : ""}
            </p>
            <ul className="mt-2 list-disc pl-5">
              {packing.items.map((item) => (
                <li key={item.id}>
                  {item.name}
                  {item.reason ? ` — ${item.reason}` : ""}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </section>
    </div>
  );
}
