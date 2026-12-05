import React from 'react';
import type { Metadata } from 'next';
import { searchHotels } from '../../lib/api';
import { HotelCard } from '../../components/HotelCard';
import { HotelIcon, SearchIcon } from '../../components/icons';

export const metadata: Metadata = {
  title: 'Hotel Search in Bangladesh | ShopnoJatra',
  description:
    'Search hotels and resorts in Bangladesh with live results from ShopnoJatra connected inventory.',
  alternates: { canonical: "/hotels" },
};

export default async function HotelsPage({
  searchParams,
}: {
  searchParams?: Promise<{
    city?: string;
    checkIn?: string;
    checkOut?: string;
    guests?: string;
    rooms?: string;
    minRating?: string;
    sort?: string;
  }>;
}) {
  const resolvedParams = searchParams ? await searchParams : {};
  let hotels: Awaited<ReturnType<typeof searchHotels>> = [];
  let searchUnavailable = false;
  try {
    hotels = await searchHotels({
    city: resolvedParams.city,
    min_star_rating: resolvedParams.minRating ? Number(resolvedParams.minRating) : undefined,
    check_in: resolvedParams.checkIn,
    check_out: resolvedParams.checkOut,
    guests: resolvedParams.guests ? Number(resolvedParams.guests) : undefined,
    rooms: resolvedParams.rooms ? Number(resolvedParams.rooms) : undefined,
    });
  } catch {
    searchUnavailable = true;
  }

  return (
    <div className="min-h-screen bg-slate-50 py-12 dark:bg-slate-950 sm:py-16">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Header */}
        <div className="mx-auto max-w-3xl text-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/20 bg-emerald-500/10 px-4 py-1 text-xs font-bold uppercase tracking-wider text-emerald-600 dark:text-emerald-400">
            <HotelIcon className="h-4 w-4" />
            <span>Connected hotel listings</span>
          </div>
          <h1 className="mt-3 font-heading text-4xl font-extrabold text-navy-900 dark:text-white sm:text-5xl">
            Hotels & Stays
          </h1>
          <p className="mt-3 text-base text-slate-600 dark:text-slate-400">
            Search connected hotel listings by city, dates, and guest count.
          </p>
        </div>

        {/* Filter / Search Bar */}
        <div className="mt-10 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <form className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-1 items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800">
              <SearchIcon className="h-4 w-4 text-slate-400" />
              <label htmlFor="hotel-search-city" className="sr-only">Search city</label>
              <input
                id="hotel-search-city"
                type="text"
                name="city"
                defaultValue={resolvedParams.city || ''}
                placeholder="Search by city (e.g. Cox's Bazar, Dhaka, Sreemangal)..."
                className="w-full bg-transparent text-sm text-navy-900 focus:outline-none dark:text-white"
              />
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <label htmlFor="hotel-search-rating" className="sr-only">Minimum hotel star rating</label>
              <select
                id="hotel-search-rating"
                name="minRating"
                defaultValue={resolvedParams.minRating || ''}
                className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs font-semibold text-slate-700 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
              >
                <option value="">All Star Ratings</option>
                <option value="5">5 Star Properties Only</option>
                <option value="4">4+ Star Properties</option>
              </select>

              <button
                type="submit"
                className="rounded-xl bg-navy-900 px-6 py-2.5 text-xs font-bold text-white shadow transition hover:bg-navy-800 dark:bg-gold-500 dark:text-navy-950"
              >
                Filter Stays
              </button>
            </div>
          </form>
        </div>

        {/* Results Counter */}
        <div className="mt-6 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
          <span>{searchUnavailable ? 'Search did not complete' : `${hotels.length} properties returned`}</span>
          <span>Prices are shown when supplied by the listing</span>
        </div>

        {/* Hotels Grid */}
        <div className="mt-6 grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-3">
          {hotels.map((hotel) => (
            <HotelCard key={hotel.id} hotel={hotel} />
          ))}
        </div>
        {searchUnavailable ? (
          <div role="alert" className="mt-8 rounded-2xl border border-amber-300 bg-amber-50 p-6 text-sm text-amber-950">
            Hotel search is temporarily unavailable. The request did not return results. Please retry.
            <a href={`/hotels${resolvedParams.city ? `?city=${encodeURIComponent(resolvedParams.city)}` : ''}`} className="ml-2 font-bold underline">Retry search</a>
          </div>
        ) : hotels.length === 0 && resolvedParams.city ? (
          <div role="status" className="mt-8 rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
            No hotels were returned for this search. Try another city or adjust your filters.
          </div>
        ) : !resolvedParams.city ? (
          <div role="status" className="mt-8 rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
            Enter a city to search connected hotel inventory.
          </div>
        ) : null}
      </div>
    </div>
  );
}
