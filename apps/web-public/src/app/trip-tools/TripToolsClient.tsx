"use client";

import { useState } from "react";
import { formatPaisaBDT, phase1aClient, type PackingList, type PriceForecast } from "../../lib/phase1a";
import { TRIP_TOOLS_STRINGS as S } from "../../lib/tripToolsStrings";

const INPUT_CLASS =
  "mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100";
const BUTTON_CLASS =
  "mt-4 min-h-[44px] rounded-lg bg-navy-900 px-4 py-2 font-bold text-white disabled:opacity-50 dark:bg-gold-500 dark:text-navy-950";

export function TripToolsClient() {
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [travelDate, setTravelDate] = useState("");
  const [price, setPrice] = useState("");
  const [forecast, setForecast] = useState<PriceForecast | null>(null);
  const [packing, setPacking] = useState<PackingList | null>(null);
  const [providerNote, setProviderNote] = useState<string | null>(null);
  const [forecastError, setForecastError] = useState<string | null>(null);
  const [packingError, setPackingError] = useState<string | null>(null);
  const [forecastLoading, setForecastLoading] = useState(false);
  const [packingLoading, setPackingLoading] = useState(false);

  async function loadForecast() {
    if (!origin.trim() || !destination.trim() || !travelDate.trim() || !price.trim()) {
      setForecastError(S.common.fillAllFields);
      return;
    }
    setForecastLoading(true);
    setForecastError(null);
    try {
      const routeKey = `flight:${origin.trim().toUpperCase()}-${destination.trim().toUpperCase()}`;
      setForecast(
        await phase1aClient.getPriceForecast(routeKey, travelDate, Math.round(parseFloat(price || "0") * 100)),
      );
    } catch {
      setForecastError(S.forecast.loadError);
    } finally {
      setForecastLoading(false);
    }
  }

  async function loadPacking() {
    if (!destination.trim() || !travelDate.trim()) {
      setPackingError(S.common.fillAllFields);
      return;
    }
    setPackingLoading(true);
    setPackingError(null);
    try {
      setPacking(
        await phase1aClient.generatePackingList({
          destination: destination.trim(),
          start_date: travelDate,
          end_date: travelDate,
          use_forecast: false,
        }),
      );
    } catch {
      setPackingError(S.packing.packingError);
    } finally {
      setPackingLoading(false);
    }
  }

  async function checkProvider() {
    const s = await phase1aClient.getLiveProviderStatus();
    setProviderNote(
      s.configured ? S.packing.providerLive : `${S.packing.providerBlockedPrefix}${s.reason}`,
    );
  }

  return (
    <div className="grid gap-6 md:grid-cols-2">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-xl font-bold">{S.forecast.title}</h2>
        <label htmlFor="tt-origin" className="mt-4 block text-sm font-semibold">{S.forecast.originLabel}</label>
        <input id="tt-origin" className={INPUT_CLASS} value={origin} onChange={(e) => setOrigin(e.target.value)} placeholder="DAC" />
        <label htmlFor="tt-destination" className="mt-3 block text-sm font-semibold">{S.forecast.destinationLabel}</label>
        <input id="tt-destination" className={INPUT_CLASS} value={destination} onChange={(e) => setDestination(e.target.value)} placeholder="CXB" />
        <label htmlFor="tt-date" className="mt-3 block text-sm font-semibold">{S.forecast.dateLabel}</label>
        <input id="tt-date" type="date" className={INPUT_CLASS} value={travelDate} onChange={(e) => setTravelDate(e.target.value)} />
        <label htmlFor="tt-price" className="mt-3 block text-sm font-semibold">{S.forecast.priceLabel}</label>
        <input id="tt-price" type="number" inputMode="decimal" min="0" className={INPUT_CLASS} value={price} onChange={(e) => setPrice(e.target.value)} placeholder="5200" />
        <button onClick={loadForecast} disabled={forecastLoading} className={BUTTON_CLASS} aria-label={S.forecast.cta}>
          {S.forecast.cta}
        </button>
        {forecastError ? <p role="alert" className="mt-3 text-sm text-red-600">{forecastError}</p> : null}
        {forecast ? (
          <div className="mt-4 text-sm">
            <p><strong>{S.forecast.currentPrice}</strong> {formatPaisaBDT(forecast.current_price_paisa)}</p>
            <p><strong>{S.forecast.estimatedPrice}</strong> {forecast.estimated_price_paisa === null ? "—" : formatPaisaBDT(forecast.estimated_price_paisa)}</p>
            <p><strong>{S.forecast.range}</strong> {forecast.lower_bound_paisa === null || forecast.upper_bound_paisa === null ? "—" : `${formatPaisaBDT(forecast.lower_bound_paisa)} – ${formatPaisaBDT(forecast.upper_bound_paisa)}`}</p>
            <p><strong>{S.forecast.movingAverage}</strong> {forecast.moving_average_paisa === null ? "—" : formatPaisaBDT(forecast.moving_average_paisa)}</p>
            <p className="mt-2 rounded-lg bg-amber-50 p-2 text-xs text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">{forecast.disclaimer}</p>
          </div>
        ) : null}
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-xl font-bold">{S.packing.title}</h2>
        <button onClick={loadPacking} disabled={packingLoading} className={BUTTON_CLASS} aria-label={S.packing.create}>
          {S.packing.create}
        </button>
        <button onClick={checkProvider} className="ml-2 mt-4 min-h-[44px] rounded-lg border border-slate-300 px-4 py-2 font-bold dark:border-slate-700">
          {S.packing.providerStatus}
        </button>
        {providerNote ? <p role="status" className="mt-3 rounded-lg bg-amber-50 p-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">{providerNote}</p> : null}
        {packingError ? <p role="alert" className="mt-3 text-sm text-red-600">{packingError}</p> : null}
        {packing ? (
          <div className="mt-4 text-sm">
            <p>
              <strong>{S.packing.sourceLabel}</strong>{" "}
              {packing.source_kind === "forecast" ? S.packing.sourceForecast : S.packing.sourceClimate}
              {packing.forecast_status === "blocked_no_provider" ? S.packing.blockedNote : ""}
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
