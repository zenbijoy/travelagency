"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import type {
  RecommendationsApiResponse,
  SavedTripPlanApiItem,
  SmartActivityItem,
  SmartTripPlanApiResponse,
} from "@shopnojatra/api-client";
import { customApiClient } from "../lib/api";
import { createSupabaseBrowserClient } from "../lib/supabase-browser";
import { BudgetEstimator } from "./BudgetEstimator";

const INTEREST_OPTIONS = [
  "Beach",
  "Mountain",
  "Adventure",
  "Cultural",
  "Historical",
  "Food",
  "Nature",
  "Photography",
];

export function TripPlannerClient({ initialDestination = "" }: { initialDestination?: string }) {
  const [destination, setDestination] = useState(initialDestination || "Cox's Bazar");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [durationDays, setDurationDays] = useState(3);
  const [travelersCount, setTravelersCount] = useState(2);
  const [budget, setBudget] = useState("25000");
  const [currency, setCurrency] = useState("BDT");
  const [travelStyle, setTravelStyle] = useState("balanced");
  const [interests, setInterests] = useState<string[]>(["Cultural", "Food"]);
  const [preferredActivities, setPreferredActivities] = useState("");
  const [accommodationPref, setAccommodationPref] = useState("mid-range");
  const [transportPref, setTransportPref] = useState("mixed");

  const [plan, setPlan] = useState<SmartTripPlanApiResponse | null>(null);
  const [savedPlans, setSavedPlans] = useState<SavedTripPlanApiItem[]>([]);
  const [recommendations, setRecommendations] = useState<RecommendationsApiResponse | null>(null);
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [shareUrl, setShareUrl] = useState("");
  const [editingActivityId, setEditingActivityId] = useState<string | null>(null);

  useEffect(() => {
    async function init() {
      try {
        const supabase = createSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        const authed = Boolean(data.session);
        setIsAuthenticated(authed);
        if (authed) {
          const plansRes = await customApiClient.discovery.listSavedPlans();
          setSavedPlans(plansRes.data || []);
        }
      } catch {
        setIsAuthenticated(false);
      }

      try {
        const recRes = await customApiClient.discovery.getRecommendations({ limit: 3 });
        if (recRes.data) setRecommendations(recRes.data);
      } catch {
        // Non-blocking recommendations
      }
    }
    init();
  }, []);

  const toggleInterest = (item: string) => {
    setInterests((prev) =>
      prev.includes(item) ? prev.filter((x) => x !== item) : [...prev, item],
    );
  };

  const handleGenerate = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setGenerating(true);
    setError("");
    setStatusMessage("");
    setShareUrl("");
    try {
      const response = await customApiClient.discovery.generateSmartTrip({
        destination: destination.trim(),
        start_date: startDate || null,
        end_date: endDate || null,
        duration_days: durationDays,
        travelers_count: travelersCount,
        budget: budget ? Number(budget) : null,
        currency,
        interests: interests.length ? interests : ["Cultural"],
        travel_style: travelStyle,
        preferred_activities: preferredActivities
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        accommodation_preference: accommodationPref,
        transportation_preference: transportPref,
        save_to_account: false,
      });
      if (response.data) {
        setPlan(response.data);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate itinerary. Please try again.");
    } finally {
      setGenerating(false);
    }
  };

  const updateActivity = (dayIndex: number, activityId: string, patch: Partial<SmartActivityItem>) => {
    if (!plan) return;
    setPlan({
      ...plan,
      days: plan.days.map((day, idx) =>
        idx !== dayIndex
          ? day
          : {
              ...day,
              activities: day.activities.map((act) =>
                act.id === activityId ? { ...act, ...patch } : act,
              ),
            },
      ),
    });
  };

  const moveActivity = (dayIndex: number, activityIndex: number, direction: -1 | 1) => {
    if (!plan) return;
    const day = plan.days[dayIndex];
    const target = activityIndex + direction;
    if (!day || target < 0 || target >= day.activities.length) return;
    const copy = [...day.activities];
    const [moved] = copy.splice(activityIndex, 1);
    copy.splice(target, 0, moved);
    setPlan({
      ...plan,
      days: plan.days.map((d, idx) => (idx === dayIndex ? { ...d, activities: copy } : d)),
    });
  };

  const removeActivity = (dayIndex: number, activityId: string) => {
    if (!plan) return;
    setPlan({
      ...plan,
      days: plan.days.map((d, idx) =>
        idx === dayIndex
          ? { ...d, activities: d.activities.filter((a) => a.id !== activityId) }
          : d,
      ),
    });
  };

  const addCustomActivity = (dayIndex: number) => {
    if (!plan) return;
    const newItem: SmartActivityItem = {
      id: `custom-${Date.now()}`,
      slot: "afternoon",
      title: "Custom Activity",
      description: "Describe your planned stop or local experience.",
      location: plan.destination,
      estimated_cost: 0,
      is_estimate: true,
      travel_time_minutes: null,
      travel_time_note: "Custom stop added by traveler.",
      alternatives: [],
    };
    setPlan({
      ...plan,
      days: plan.days.map((d, idx) =>
        idx === dayIndex ? { ...d, activities: [...d.activities, newItem] } : d,
      ),
    });
    setEditingActivityId(newItem.id);
  };

  const handleSavePlan = async () => {
    if (!plan) return;
    if (!isAuthenticated) {
      setError("Please sign in to save, duplicate, or share your itinerary.");
      return;
    }
    setSaving(true);
    setError("");
    setStatusMessage("");
    try {
      if (plan.plan_id) {
        const res = await customApiClient.discovery.updatePlan(plan.plan_id, {
          title: plan.title,
          duration_days: plan.duration_days,
          travelers_count: plan.travelers_count,
          budget: Number(plan.total_estimated_cost || 0),
          itinerary_data: plan as unknown as Record<string, unknown>,
        });
        if (res.data) {
          setStatusMessage("Itinerary changes saved to your account.");
          const plansRes = await customApiClient.discovery.listSavedPlans();
          setSavedPlans(plansRes.data || []);
        }
      } else {
        const res = await customApiClient.discovery.savePlan({
          title: plan.title,
          destination: plan.destination,
          start_date: plan.start_date || null,
          end_date: plan.end_date || null,
          duration_days: plan.duration_days,
          travelers_count: plan.travelers_count,
          budget: Number(plan.total_estimated_cost || 0),
          currency: plan.currency,
          travel_style: plan.travel_style,
          accommodation_preference: plan.accommodation_preference,
          transportation_preference: plan.transportation_preference,
          interests,
          itinerary_data: plan as unknown as Record<string, unknown>,
          summary: `${plan.duration_days}-day ${plan.travel_style} trip to ${plan.destination}`,
        });
        if (res.data) {
          setPlan({ ...plan, plan_id: res.data.id });
          setStatusMessage("Itinerary saved to your account.");
          const plansRes = await customApiClient.discovery.listSavedPlans();
          setSavedPlans(plansRes.data || []);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save itinerary.");
    } finally {
      setSaving(false);
    }
  };

  const handleDuplicate = async (planId: string) => {
    try {
      const res = await customApiClient.discovery.duplicatePlan(planId);
      if (res.data) {
        setSavedPlans((prev) => [res.data!, ...prev]);
        setStatusMessage("Itinerary duplicated.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not duplicate itinerary.");
    }
  };

  const handleDelete = async (planId: string) => {
    try {
      await customApiClient.discovery.deletePlan(planId);
      setSavedPlans((prev) => prev.filter((p) => p.id !== planId));
      if (plan?.plan_id === planId) {
        setPlan({ ...plan, plan_id: null });
      }
      setStatusMessage("Itinerary deleted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete itinerary.");
    }
  };

  const handleShare = async (planId: string) => {
    try {
      const res = await customApiClient.discovery.sharePlan(planId, true);
      if (res.data?.share_token) {
        const path = `/planner/shared/${res.data.share_token}`;
        setShareUrl(typeof window !== "undefined" ? `${window.location.origin}${path}` : path);
        setStatusMessage("Public share link generated (private account details excluded).");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not share itinerary.");
    }
  };

  const loadSavedPlan = (saved: SavedTripPlanApiItem) => {
    const raw = saved.itinerary_data as unknown as SmartTripPlanApiResponse;
    if (raw && Array.isArray(raw.days)) {
      setPlan({ ...raw, plan_id: saved.id, title: saved.title });
      setStatusMessage(`Loaded "${saved.title}".`);
    }
  };

  return (
    <div className="space-y-10">
      {/* Planner Form */}
      <form
        onSubmit={handleGenerate}
        className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300 lg:col-span-2">
            Destination or preferred region
            <input
              required
              value={destination}
              onChange={(e) => setDestination(e.target.value)}
              placeholder="e.g. Cox's Bazar, Sajek Valley, Sylhet"
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Start date (optional)
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            End date (optional)
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Duration (days)
            <input
              type="number"
              min={1}
              max={14}
              value={durationDays}
              onChange={(e) => setDurationDays(Math.min(14, Math.max(1, Number(e.target.value) || 1)))}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Travelers
            <input
              type="number"
              min={1}
              max={20}
              value={travelersCount}
              onChange={(e) => setTravelersCount(Math.min(20, Math.max(1, Number(e.target.value) || 1)))}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Target budget ({currency})
            <input
              type="number"
              min={0}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              placeholder="25000"
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Currency
            <select
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="BDT">BDT</option>
              <option value="USD">USD</option>
            </select>
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Travel style
            <select
              value={travelStyle}
              onChange={(e) => setTravelStyle(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="balanced">Balanced</option>
              <option value="relaxed">Relaxed</option>
              <option value="adventure">Adventure</option>
              <option value="honeymoon">Honeymoon</option>
              <option value="family">Family</option>
              <option value="budget">Budget</option>
              <option value="luxury">Luxury</option>
            </select>
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Accommodation preference
            <select
              value={accommodationPref}
              onChange={(e) => setAccommodationPref(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="budget">Budget Guesthouse</option>
              <option value="mid-range">Mid-range Hotel</option>
              <option value="boutique">Boutique Stay</option>
              <option value="resort">Resort</option>
              <option value="eco-cottage">Eco-Cottage</option>
            </select>
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Transportation preference
            <select
              value={transportPref}
              onChange={(e) => setTransportPref(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="mixed">Mixed</option>
              <option value="public">Public Bus / Coach</option>
              <option value="train">Train</option>
              <option value="flight">Domestic Flight</option>
              <option value="private">Private Car / Jeep</option>
            </select>
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Preferred activities (comma-separated)
            <input
              value={preferredActivities}
              onChange={(e) => setPreferredActivities(e.target.value)}
              placeholder="e.g. Kayaking, Tea tasting"
              className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
        </div>

        <div className="mt-4">
          <p className="text-xs font-bold text-slate-600 dark:text-slate-300">Interests</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {INTEREST_OPTIONS.map((item) => {
              const active = interests.includes(item);
              return (
                <button
                  key={item}
                  type="button"
                  onClick={() => toggleInterest(item)}
                  className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "bg-navy-900 text-white dark:bg-gold-500 dark:text-navy-950"
                      : "border border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300"
                  }`}
                >
                  {item}
                </button>
              );
            })}
          </div>
        </div>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 pt-4 dark:border-slate-800">
          <p className="text-xs text-slate-500">
            AI itineraries provide planning estimates only — never live reservations or confirmed supplier pricing.
          </p>
          <button
            type="submit"
            disabled={generating}
            className="rounded-xl bg-navy-900 px-6 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-navy-800 disabled:opacity-50 dark:bg-gold-500 dark:text-navy-950"
          >
            {generating ? "Generating Itinerary..." : "Generate Smart Itinerary"}
          </button>
        </div>
      </form>

      {error && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error}
          {!isAuthenticated && (
            <Link href="/auth/login?next=/planner" className="ml-2 font-bold underline">
              Sign in
            </Link>
          )}
        </div>
      )}

      {statusMessage && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          {statusMessage}
          {shareUrl && (
            <div className="mt-2">
              <span className="font-semibold">Public share link: </span>
              <Link href={shareUrl} className="font-mono text-xs underline">
                {shareUrl}
              </Link>
            </div>
          )}
        </div>
      )}

      {/* Generated & Editable Itinerary */}
      {plan && (
        <section className="space-y-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4 dark:border-slate-800">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-amber-100 px-3 py-1 text-[11px] font-bold uppercase text-amber-900">
                  AI-Generated Estimate ({plan.provider})
                </span>
                <span className="rounded-full bg-slate-100 px-3 py-1 text-[11px] font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                  {plan.duration_days} days • {plan.travelers_count} traveler(s)
                </span>
              </div>
              <input
                aria-label="Itinerary title"
                value={plan.title}
                onChange={(e) => setPlan({ ...plan, title: e.target.value })}
                className="mt-2 w-full bg-transparent font-heading text-2xl font-extrabold text-navy-900 focus:outline-none dark:text-white"
              />
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => handleGenerate()}
                disabled={generating}
                className="rounded-xl border border-slate-300 px-4 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200"
              >
                Regenerate
              </button>
              <button
                type="button"
                onClick={handleSavePlan}
                disabled={saving}
                className="rounded-xl bg-navy-900 px-4 py-2 text-xs font-bold text-white hover:bg-navy-800 dark:bg-gold-500 dark:text-navy-950"
              >
                {saving ? "Saving..." : plan.plan_id ? "Save Changes" : "Save Itinerary"}
              </button>
              {plan.plan_id && (
                <button
                  type="button"
                  onClick={() => handleShare(plan.plan_id!)}
                  className="rounded-xl border border-gold-500 px-4 py-2 text-xs font-bold text-navy-900 dark:text-gold-400"
                >
                  Share Link
                </button>
              )}
            </div>
          </div>

          {/* Data Availability Notes */}
          {plan.data_availability_notes.length > 0 && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 text-xs text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
              <p className="font-bold">Transparency & Data Availability</p>
              <ul className="mt-1 list-disc space-y-1 pl-4">
                {plan.data_availability_notes.map((note, idx) => (
                  <li key={idx}>{note}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Day-by-Day Schedule Editor */}
          <div className="space-y-6">
            {plan.days.map((day, dayIndex) => (
              <div key={day.day_number} className="rounded-2xl border border-slate-200 p-5 dark:border-slate-800">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-heading text-lg font-bold text-navy-900 dark:text-white">
                    Day {day.day_number}: {day.theme}
                  </h3>
                  <button
                    type="button"
                    onClick={() => addCustomActivity(dayIndex)}
                    className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-bold text-navy-900 hover:bg-slate-50 dark:border-slate-700 dark:text-gold-400"
                  >
                    + Add Activity
                  </button>
                </div>

                <div className="mt-4 space-y-3">
                  {day.activities.map((act, actIndex) => {
                    const isEditing = editingActivityId === act.id;
                    return (
                      <div
                        key={act.id}
                        className="rounded-xl border border-slate-100 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-950"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="rounded-md bg-navy-900 px-2.5 py-0.5 text-[11px] font-bold uppercase text-white dark:bg-gold-500 dark:text-navy-950">
                              {act.slot}
                            </span>
                            <span className="text-xs font-semibold text-slate-500">{act.location}</span>
                          </div>
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => moveActivity(dayIndex, actIndex, -1)}
                              disabled={actIndex === 0}
                              className="rounded border border-slate-200 px-2 py-1 text-[11px] font-bold disabled:opacity-30 dark:border-slate-700"
                            >
                              Up
                            </button>
                            <button
                              type="button"
                              onClick={() => moveActivity(dayIndex, actIndex, 1)}
                              disabled={actIndex === day.activities.length - 1}
                              className="rounded border border-slate-200 px-2 py-1 text-[11px] font-bold disabled:opacity-30 dark:border-slate-700"
                            >
                              Down
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingActivityId(isEditing ? null : act.id)}
                              className="rounded border border-slate-200 px-2 py-1 text-[11px] font-bold dark:border-slate-700"
                            >
                              {isEditing ? "Done" : "Edit"}
                            </button>
                            <button
                              type="button"
                              onClick={() => removeActivity(dayIndex, act.id)}
                              className="rounded border border-red-200 px-2 py-1 text-[11px] font-bold text-red-700 dark:border-red-900 dark:text-red-400"
                            >
                              Remove
                            </button>
                          </div>
                        </div>

                        {isEditing ? (
                          <div className="mt-3 grid gap-2 sm:grid-cols-2">
                            <input
                              value={act.title}
                              onChange={(e) => updateActivity(dayIndex, act.id, { title: e.target.value })}
                              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
                            />
                            <input
                              type="number"
                              min={0}
                              value={Number(act.estimated_cost || 0)}
                              onChange={(e) =>
                                updateActivity(dayIndex, act.id, { estimated_cost: Number(e.target.value) || 0 })
                              }
                              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
                            />
                            <textarea
                              value={act.description}
                              onChange={(e) => updateActivity(dayIndex, act.id, { description: e.target.value })}
                              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm sm:col-span-2 dark:border-slate-700 dark:bg-slate-900"
                            />
                          </div>
                        ) : (
                          <>
                            <h4 className="mt-2 font-bold text-navy-900 dark:text-white">{act.title}</h4>
                            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{act.description}</p>
                            <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-slate-500">
                              <span className="font-semibold text-amber-700 dark:text-amber-400">
                                Est. Cost: {plan.currency} {Number(act.estimated_cost || 0).toLocaleString()} (AI Estimate)
                              </span>
                              {act.travel_time_note && <span>Transit: {act.travel_time_note}</span>}
                            </div>
                            {act.alternatives.length > 0 && (
                              <p className="mt-1.5 text-xs text-slate-500">
                                Alternative: {act.alternatives.join(" / ")}
                              </p>
                            )}
                          </>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>

          {/* Practical Tips */}
          {plan.practical_tips.length > 0 && (
            <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-950">
              <h3 className="text-sm font-bold text-navy-900 dark:text-white">Practical Travel Tips</h3>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-600 dark:text-slate-300">
                {plan.practical_tips.map((tip, idx) => (
                  <li key={idx}>{tip}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {/* Integrated Budget Estimator */}
      <BudgetEstimator
        initialTravelers={plan?.travelers_count || travelersCount}
        initialCurrency={plan?.currency || currency}
      />

      {/* Saved Trips (Authenticated) */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="font-heading text-xl font-bold text-navy-900 dark:text-white">Saved Trip Plans</h2>
        {!isAuthenticated ? (
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
            <Link href="/auth/login?next=/planner" className="font-bold text-navy-900 underline dark:text-gold-400">
              Sign in
            </Link>{" "}
            to save, edit, duplicate, and share your custom itineraries across devices.
          </p>
        ) : savedPlans.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
            No saved trip plans yet. Generate an itinerary above and click Save Itinerary.
          </p>
        ) : (
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {savedPlans.map((item) => (
              <article key={item.id} className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                <h3 className="font-bold text-navy-900 dark:text-white">{item.title}</h3>
                <p className="mt-1 text-xs text-slate-500">
                  {item.destination} • {item.duration_days} days • {item.travelers_count} traveler(s)
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => loadSavedPlan(item)}
                    className="rounded-lg bg-navy-900 px-3 py-1.5 text-xs font-bold text-white dark:bg-gold-500 dark:text-navy-950"
                  >
                    Open
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDuplicate(item.id)}
                    className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-bold dark:border-slate-700"
                  >
                    Duplicate
                  </button>
                  <button
                    type="button"
                    onClick={() => handleShare(item.id)}
                    className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-bold dark:border-slate-700"
                  >
                    Share
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(item.id)}
                    className="rounded-lg border border-red-200 px-3 py-1.5 text-xs font-bold text-red-700 dark:border-red-900 dark:text-red-400"
                  >
                    Delete
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      {/* Personalized / Popular Destination Recommendations */}
      {recommendations && recommendations.items.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-heading text-xl font-bold text-navy-900 dark:text-white">
              {recommendations.personalized ? "Recommended for You" : "Popular Destinations"}
            </h2>
            <span className="text-xs text-slate-500">{recommendations.basis}</span>
          </div>
          <div className="mt-4 grid gap-4 md:grid-cols-3">
            {recommendations.items.map((rec) => (
              <Link
                key={rec.destination.id}
                href={`/destinations/${rec.destination.slug}`}
                className="rounded-xl border border-slate-200 p-4 transition hover:border-navy-900 dark:border-slate-800"
              >
                <p className="text-xs font-bold uppercase text-gold-600">{rec.destination.category}</p>
                <h3 className="mt-1 font-bold text-navy-900 dark:text-white">{rec.destination.name}</h3>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">{rec.reasons[0]}</p>
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
