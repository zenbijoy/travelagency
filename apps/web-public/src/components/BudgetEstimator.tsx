"use client";

import { useState } from "react";
import type { BudgetEstimateApiResponse } from "@shopnojatra/api-client";
import { customApiClient } from "../lib/api";

interface BudgetEstimatorProps {
  initialTravelers?: number;
  initialCurrency?: string;
  initialAccommodation?: number;
  initialTransportation?: number;
  initialFood?: number;
  initialActivities?: number;
  initialAdditional?: number;
}

export function BudgetEstimator({
  initialTravelers = 2,
  initialCurrency = "BDT",
  initialAccommodation = 12000,
  initialTransportation = 6000,
  initialFood = 7000,
  initialActivities = 5000,
  initialAdditional = 2500,
}: BudgetEstimatorProps) {
  const [travelers, setTravelers] = useState(initialTravelers);
  const [currency, setCurrency] = useState(initialCurrency);
  const [targetCurrency, setTargetCurrency] = useState("");
  const [accommodation, setAccommodation] = useState(initialAccommodation);
  const [transportation, setTransportation] = useState(initialTransportation);
  const [food, setFood] = useState(initialFood);
  const [activities, setActivities] = useState(initialActivities);
  const [additional, setAdditional] = useState(initialAdditional);
  const [result, setResult] = useState<BudgetEstimateApiResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const localEstimatedTotal =
    Number(accommodation || 0) +
    Number(transportation || 0) +
    Number(food || 0) +
    Number(activities || 0) +
    Number(additional || 0);
  const localPerPerson = travelers > 0 ? localEstimatedTotal / travelers : localEstimatedTotal;

  const calculateOnServer = async () => {
    setLoading(true);
    setError("");
    try {
      const response = await customApiClient.discovery.estimateBudget({
        travelers_count: travelers,
        currency,
        target_currency: targetCurrency.trim() ? targetCurrency.trim().toUpperCase() : null,
        accommodation_estimate: Number(accommodation || 0),
        transportation_estimate: Number(transportation || 0),
        food_estimate: Number(food || 0),
        activity_estimate: Number(activities || 0),
        additional_expenses_estimate: Number(additional || 0),
      });
      if (response.data) {
        setResult(response.data);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach budget calculator service.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section
      aria-labelledby="budget-estimator-heading"
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="inline-block rounded-full bg-amber-100 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-amber-900 dark:bg-amber-900/40 dark:text-amber-300">
            Planning Estimates Only
          </span>
          <h2 id="budget-estimator-heading" className="mt-2 font-heading text-xl font-bold text-navy-900 dark:text-white">
            Trip Budget Estimator
          </h2>
        </div>
        <button
          type="button"
          onClick={calculateOnServer}
          disabled={loading}
          className="rounded-xl bg-navy-900 px-4 py-2 text-xs font-bold text-white transition hover:bg-navy-800 disabled:opacity-50 dark:bg-gold-500 dark:text-navy-950"
        >
          {loading ? "Calculating..." : "Verify Exact Total"}
        </button>
      </div>

      <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
        All amounts below are planning estimates and are kept separate from confirmed supplier quotes.
      </p>

      <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
          Travelers
          <input
            type="number"
            min={1}
            max={50}
            value={travelers}
            onChange={(e) => setTravelers(Math.max(1, Number(e.target.value) || 1))}
            className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
          />
        </label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
          Currency
          <select
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
            className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="BDT">BDT (Bangladeshi Taka)</option>
            <option value="USD">USD</option>
          </select>
        </label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
          Accommodation (Est.)
          <input
            type="number"
            min={0}
            value={accommodation}
            onChange={(e) => setAccommodation(Math.max(0, Number(e.target.value) || 0))}
            className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
          />
        </label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
          Transportation (Est.)
          <input
            type="number"
            min={0}
            value={transportation}
            onChange={(e) => setTransportation(Math.max(0, Number(e.target.value) || 0))}
            className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
          />
        </label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
          Food & Dining (Est.)
          <input
            type="number"
            min={0}
            value={food}
            onChange={(e) => setFood(Math.max(0, Number(e.target.value) || 0))}
            className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
          />
        </label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
          Activities (Est.)
          <input
            type="number"
            min={0}
            value={activities}
            onChange={(e) => setActivities(Math.max(0, Number(e.target.value) || 0))}
            className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
          />
        </label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
          Additional Expenses (Est.)
          <input
            type="number"
            min={0}
            value={additional}
            onChange={(e) => setAdditional(Math.max(0, Number(e.target.value) || 0))}
            className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
          />
        </label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
          Target currency (optional)
          <input
            value={targetCurrency}
            onChange={(e) => setTargetCurrency(e.target.value)}
            placeholder="e.g. USD"
            className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
          />
        </label>
      </div>

      {error && (
        <p role="alert" className="mt-3 text-xs font-semibold text-red-600">
          {error}
        </p>
      )}

      <div className="mt-6 grid gap-4 rounded-xl bg-slate-50 p-4 dark:bg-slate-950 sm:grid-cols-3">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Estimated Total ({result?.currency || currency})
          </p>
          <p className="mt-1 text-2xl font-extrabold text-navy-900 dark:text-white">
            {(result ? Number(result.total_estimated_cost) : localEstimatedTotal).toLocaleString()}
          </p>
          <p className="text-[11px] text-amber-700 dark:text-amber-400">AI / Planning Estimate</p>
        </div>
        <div>
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Per-Person Estimate
          </p>
          <p className="mt-1 text-2xl font-extrabold text-navy-900 dark:text-white">
            {(result ? Number(result.per_person_estimated_cost) : Math.round(localPerPerson)).toLocaleString()}
          </p>
          <p className="text-[11px] text-slate-500">For {travelers} traveler(s)</p>
        </div>
        <div>
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Confirmed Supplier Total
          </p>
          <p className="mt-1 text-2xl font-extrabold text-emerald-700 dark:text-emerald-400">
            {(result ? Number(result.total_confirmed_cost) : 0).toLocaleString()}
          </p>
          <p className="text-[11px] text-slate-500">Requires live supplier quote</p>
        </div>
      </div>

      {result?.fx_note && (
        <p className="mt-3 text-xs text-slate-600 dark:text-slate-400">{result.fx_note}</p>
      )}
    </section>
  );
}
