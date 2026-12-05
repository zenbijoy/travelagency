import React from 'react';
import type { Metadata } from 'next';
import { searchFlights } from '../../lib/api';
import { FlightCard } from '../../components/FlightCard';
import { PlaneIcon, FilterIcon, CalendarIcon, MapPinIcon } from '../../components/icons';

export const metadata: Metadata = {
  title: 'Flight Search | ShopnoJatra',
  description:
    'Search domestic and international flight inventory available through ShopnoJatra connected services.',
  alternates: { canonical: "/flights" },
};

export default async function FlightsPage({
  searchParams,
}: {
  searchParams?: Promise<{
    origin?: string;
    destination?: string;
    date?: string;
    cabin?: string;
    airline?: string;
    stops?: string;
  }>;
}) {
  const resolvedParams = searchParams ? await searchParams : {};
  const origin = resolvedParams.origin || '';
  const destination = resolvedParams.destination || '';
  const date = resolvedParams.date || new Date().toISOString().slice(0, 10);

  let flights = [] as Awaited<ReturnType<typeof searchFlights>>;
  let searchUnavailable = false;
  if (origin && destination) {
    try {
      flights = await searchFlights({ origin, destination, departure_date: date, cabin_class: resolvedParams.cabin });
    } catch {
      searchUnavailable = true;
    }
  }

  if (resolvedParams.airline) {
    flights = flights.filter((f) =>
      f.airline.toLowerCase().includes(resolvedParams.airline?.toLowerCase() || '')
    );
  }


  return (
    <div className="min-h-screen bg-slate-50 py-10 dark:bg-slate-950">
      {/* Search Bar Strip */}
      <div className="border-b border-slate-200 bg-white py-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <form className="flex flex-wrap items-center gap-4">
            <div className="flex flex-1 items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 dark:border-slate-700 dark:bg-slate-800">
              <MapPinIcon className="h-4 w-4 text-slate-400" />
              <div className="flex-1">
                <label htmlFor="flight-search-origin" className="block text-[10px] font-bold uppercase text-slate-400">From</label>
                <select
                  id="flight-search-origin"
                  name="origin"
                  defaultValue={origin}
                  required
                  className="w-full bg-transparent font-heading text-sm font-bold text-navy-900 focus:outline-none dark:text-white"
                >
                  <option value="DAC">Dhaka (DAC)</option>
                  <option value="CGP">Chattogram (CGP)</option>
                  <option value="CXB">Cox’s Bazar (CXB)</option>
                  <option value="ZYL">Sylhet (ZYL)</option>
                </select>
              </div>
            </div>

            <div className="flex flex-1 items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 dark:border-slate-700 dark:bg-slate-800">
              <MapPinIcon className="h-4 w-4 text-slate-400" />
              <div className="flex-1">
                <label htmlFor="flight-search-destination" className="block text-[10px] font-bold uppercase text-slate-400">To</label>
                <select
                  id="flight-search-destination"
                  name="destination"
                  defaultValue={destination}
                  required
                  className="w-full bg-transparent font-heading text-sm font-bold text-navy-900 focus:outline-none dark:text-white"
                >
                  <option value="CXB">Cox’s Bazar (CXB)</option>
                  <option value="DAC">Dhaka (DAC)</option>
                  <option value="CGP">Chattogram (CGP)</option>
                  <option value="ZYL">Sylhet (ZYL)</option>
                  <option value="DXB">Dubai (DXB)</option>
                </select>
              </div>
            </div>

            <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 dark:border-slate-700 dark:bg-slate-800">
              <CalendarIcon className="h-4 w-4 text-slate-400" />
              <div>
                <label htmlFor="flight-search-date" className="block text-[10px] font-bold uppercase text-slate-400">Date</label>
                <input
                  id="flight-search-date"
                  type="date"
                  name="date"
                  defaultValue={date}
                  min={new Date().toISOString().slice(0, 10)}
                  required
                  className="bg-transparent font-heading text-sm font-bold text-navy-900 focus:outline-none dark:text-white"
                />
              </div>
            </div>

            <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 dark:border-slate-700 dark:bg-slate-800">
              <label htmlFor="flight-search-cabin" className="text-[10px] font-bold uppercase text-slate-400">Cabin</label>
              <select id="flight-search-cabin" name="cabin" defaultValue={resolvedParams.cabin || 'economy'} className="bg-transparent font-heading text-sm font-bold text-navy-900 focus:outline-none dark:text-white">
                <option value="economy">Economy</option>
                <option value="premium_economy">Premium economy</option>
                <option value="business">Business</option>
                <option value="first">First</option>
              </select>
            </div>

            <button
              type="submit"
              className="rounded-xl bg-navy-900 px-6 py-3.5 font-heading text-sm font-bold text-white shadow transition hover:bg-navy-800 dark:bg-gold-500 dark:text-navy-950"
            >
              Update Search
            </button>
          </form>
        </div>
      </div>

      {/* Main Flights Content */}
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-4">
          {/* LEFT SIDEBAR: FILTERS */}
          <div className="space-y-6">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center gap-2 border-b border-slate-100 pb-3 font-heading text-sm font-bold text-navy-900 dark:border-slate-800 dark:text-white">
                <FilterIcon className="h-4 w-4 text-gold-500" />
                <span>Filter Flights</span>
              </div>

              <p className="mt-4 text-xs leading-5 text-slate-500">Stop count is not provided by the current flight response.</p>

              {/* Airlines Filter */}
              <div className="mt-6 border-t border-slate-100 pt-4 dark:border-slate-800">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400">Airlines</h4>
                <div className="mt-2 space-y-2 text-xs">
                  {[
                    'Biman Bangladesh',
                    'US-Bangla',
                    'Novoair',
                    'Air Astra',
                  ].map((air) => (
                    <a
                      key={air}
                      href={`/flights?origin=${origin}&destination=${destination}&date=${date}&airline=${encodeURIComponent(air)}`}
                      className="block text-slate-700 hover:text-navy-900 dark:text-slate-300"
                    >
                      {air}
                    </a>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* RIGHT 3 COLUMNS: FLIGHT RESULTS */}
          <div className="lg:col-span-3">
            <div className="flex items-center justify-between pb-4">
              <div>
                <h2 className="font-heading text-xl font-bold text-navy-900 dark:text-white">
                  {origin || 'Select origin'} → {destination || 'Select destination'} Flights
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {origin && destination ? `${flights.length} flight options returned for ${date}` : 'Choose an origin, destination, and departure date to search.'}
                </p>
              </div>
            </div>

            {searchUnavailable ? (
              <div role="alert" className="rounded-2xl border border-amber-300 bg-amber-50 p-8 text-center text-sm text-amber-950">
                Flight search is temporarily unavailable. Your search was not completed. Please retry in a moment.
                <a href="/flights" className="ml-2 font-bold underline">Retry</a>
              </div>
            ) : flights.length === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center dark:border-slate-800 dark:bg-slate-900">
                <PlaneIcon className="mx-auto h-12 w-12 text-slate-300 dark:text-slate-700" />
                <h3 className="mt-4 font-heading text-lg font-bold text-navy-900 dark:text-white">
                  {origin && destination ? 'No Flights Found' : 'Search for flights'}
                </h3>
                <p className="mt-1 text-xs text-slate-500">
                  {origin && destination ? 'No flights were returned for this search. Try another route or date.' : 'Choose your route and date above to search connected flight inventory.'}
                </p>
                <a
                  href="/flights"
                  className="mt-4 inline-block rounded-xl bg-navy-900 px-5 py-2 text-xs font-bold text-white dark:bg-gold-500 dark:text-navy-950"
                >
                  Reset Search
                </a>
              </div>
            ) : (
              <div className="space-y-4">
                {flights.map((flight) => (
                  <FlightCard key={flight.id} flight={flight} />
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
