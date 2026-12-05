import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { customApiClient } from "../../../../lib/api";

export const metadata: Metadata = {
  title: "Shared Trip Itinerary | ShopnoJatra",
  description: "View a shared ShopnoJatra trip itinerary.",
};

export default async function SharedTripPage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  let plan: Awaited<ReturnType<typeof customApiClient.discovery.getSharedPlan>>["data"] | null = null;
  try {
    const res = await customApiClient.discovery.getSharedPlan(token);
    plan = res.data || null;
  } catch {
    plan = null;
  }

  if (!plan) {
    notFound();
  }

  const days = Array.isArray((plan.itinerary_data as { days?: unknown[] })?.days)
    ? ((plan.itinerary_data as { days: Array<{ day_number: number; theme: string; activities?: Array<{ id?: string; slot?: string; title: string; description: string; location?: string }> }> }).days)
    : [];

  return (
    <div className="min-h-screen bg-slate-50 py-12 dark:bg-slate-950">
      <div className="mx-auto max-w-4xl px-4 sm:px-6 lg:px-8">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
          <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold uppercase text-amber-900">
            Shared Itinerary (Planning Estimate)
          </span>
          <h1 className="mt-3 font-heading text-3xl font-extrabold text-navy-900 dark:text-white">
            {plan.title}
          </h1>
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
            {plan.destination} • {plan.duration_days} days • {plan.travelers_count} traveler(s)
          </p>

          <div className="mt-6 space-y-4">
            {days.map((day) => (
              <div key={day.day_number} className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                <h2 className="font-bold text-navy-900 dark:text-white">
                  Day {day.day_number}: {day.theme}
                </h2>
                <div className="mt-3 space-y-2">
                  {(day.activities || []).map((act, idx) => (
                    <div key={act.id || idx} className="rounded-lg bg-slate-50 p-3 text-sm dark:bg-slate-950">
                      <span className="text-[11px] font-bold uppercase text-gold-600">{act.slot}</span>
                      <p className="font-semibold text-navy-900 dark:text-white">{act.title}</p>
                      <p className="text-xs text-slate-600 dark:text-slate-300">{act.description}</p>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <div className="mt-6 flex gap-3">
            <Link
              href={`/planner?destination=${encodeURIComponent(plan.destination)}`}
              className="rounded-xl bg-navy-900 px-5 py-2.5 text-xs font-bold text-white dark:bg-gold-500 dark:text-navy-950"
            >
              Plan Your Own Trip
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
