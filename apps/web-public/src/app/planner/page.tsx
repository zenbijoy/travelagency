import type { Metadata } from "next";
import { TripPlannerClient } from "../../components/TripPlannerClient";
import { VoiceAssistantPanel } from "../../components/shopnojatra/Phase1bWidgets";

export const metadata: Metadata = {
  title: "AI Smart Trip Planner & Budget Estimator | ShopnoJatra",
  description:
    "Generate structured day-by-day travel itineraries, customize activities, estimate trip budgets, and save or share your plans.",
  alternates: { canonical: "/planner" },
};

export default async function PlannerPage({
  searchParams,
}: {
  searchParams?: Promise<{ destination?: string }>;
}) {
  const resolved = searchParams ? await searchParams : {};
  return (
    <div className="min-h-screen bg-slate-50 py-12 dark:bg-slate-950 sm:py-16">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-3xl text-center">
          <span className="inline-block rounded-full border border-gold-500/30 bg-gold-500/10 px-4 py-1 text-xs font-bold uppercase tracking-wider text-gold-600 dark:text-gold-400">
            AI Travel Concierge
          </span>
          <h1 className="mt-3 font-heading text-4xl font-extrabold text-navy-900 dark:text-white sm:text-5xl">
            Smart Trip Planner
          </h1>
          <p className="mt-3 text-base text-slate-600 dark:text-slate-400">
            Build personalized day-by-day itineraries with transparent cost estimates, editable schedules, and budget breakdowns.
          </p>
        </div>

        <div className="mt-10">
          <TripPlannerClient initialDestination={resolved.destination || ""} />
        </div>

        <div className="mt-8">
          <VoiceAssistantPanel />
        </div>
      </div>
    </div>
  );
}
