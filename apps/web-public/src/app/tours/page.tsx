import type { Metadata } from 'next';
import { getTours } from '../../lib/api';
import { TourDiscovery } from '../../components/TourDiscovery';
import { CompassIcon } from '../../components/icons';

export const metadata: Metadata = {
  title: 'Curated Tour Packages in Bangladesh | ShopnoJatra',
  description:
    'Explore published travel itineraries and tour packages from the ShopnoJatra itinerary marketplace.',
  alternates: { canonical: "/tours" },
};

export default async function ToursPage({
  searchParams,
}: {
  searchParams?: Promise<{
    dest?: string;
    difficulty?: string;
  }>;
}) {
  const resolvedParams = searchParams ? await searchParams : {};
  let tours: Awaited<ReturnType<typeof getTours>> = [];
  let searchUnavailable = false;
  try {
    tours = await getTours(resolvedParams.dest);
  } catch {
    searchUnavailable = true;
  }

  return (
    <div className="min-h-screen bg-slate-50 py-12 dark:bg-slate-950 sm:py-16">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Header */}
        <div className="mx-auto max-w-3xl text-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/20 bg-gold-500/10 px-4 py-1 text-xs font-bold uppercase tracking-wider text-gold-600 dark:text-gold-400">
            <CompassIcon className="h-4 w-4" />
            <span>All-Inclusive Bengal Expeditions</span>
          </div>
          <h1 className="mt-3 font-heading text-4xl font-extrabold text-navy-900 dark:text-white sm:text-5xl">
            Curated Tour Packages
          </h1>
          <p className="mt-3 text-base text-slate-600 dark:text-slate-400">
            Carefully designed travel journeys featuring expert hill & river guides, 4x4 safaris, and authentic feasts.
          </p>
        </div>

        {searchUnavailable ? (
          <div role="alert" className="mt-8 rounded-2xl border border-amber-300 bg-amber-50 p-6 text-sm text-amber-950">
            Itinerary search is temporarily unavailable. Please retry.
            <a href={`/tours${resolvedParams.dest ? `?dest=${encodeURIComponent(resolvedParams.dest)}` : ''}`} className="ml-2 font-bold underline">Retry search</a>
          </div>
        ) : tours.length === 0 ? (
          <div role="status" className="mt-8 rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
            No published itineraries were returned for this search.
          </div>
        ) : (
          <TourDiscovery tours={tours} />
        )}
      </div>
    </div>
  );
}
