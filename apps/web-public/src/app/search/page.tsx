import type { Metadata } from "next";
import Link from "next/link";
import { getDestinations, searchHotels, getTours } from "@/lib/api";
import { DestinationCard } from "@/components/DestinationCard";
import { TourCard } from "@/components/TourCard";

export const metadata: Metadata = {
  title: "Search Travel Destinations and Tours | ShopnoJatra",
  description: "Search destination guides, connected hotels, and published itineraries.",
  alternates: { canonical: "/search" },
};

export default async function SearchPage({
  searchParams,
}: {
  searchParams?: Promise<{
    q?: string; city?: string; destination?: string; category?: string;
    sort?: string; minPrice?: string; maxPrice?: string; duration?: string;
    checkIn?: string; checkOut?: string; guests?: string;
  }>;
}) {
  const params = (await searchParams) || {};
  const query = params.q?.trim() || "";
  const city = params.city?.trim();
  const destination = params.destination?.trim();
  const category = params.category?.trim();
  const sort = params.sort || "featured";
  const minPrice = Number(params.minPrice);
  const maxPrice = Number(params.maxPrice);
  const duration = params.duration;
  const [destinations, hotelResult, tourResult] = await Promise.all([
    getDestinations(),
    city
      ? searchHotels({
          city,
          check_in: params.checkIn,
          check_out: params.checkOut,
          guests: params.guests ? Number(params.guests) : undefined,
        }).then((items) => ({ items, error: false })).catch(() => ({ items: [], error: true }))
      : Promise.resolve({ items: [], error: false }),
    getTours(destination).then((items) => ({ items, error: false })).catch(() => ({ items: [], error: true })),
  ]);

  let destinationResults = destinations.filter((item) => {
    const textMatch = !query || [item.name, item.division, item.tagline].some((value) => value.toLowerCase().includes(query.toLowerCase()));
    const categoryMatch = !category || category === "All" || item.category === category;
    return textMatch && categoryMatch;
  });

  let tourResults = tourResult.items.filter((item) => {
    const textMatch = !query || [item.title, item.destinationName, item.subtitle].some((value) => value.toLowerCase().includes(query.toLowerCase()));
    const priceMatch =
      (!Number.isFinite(minPrice) || !minPrice || (item.startingPriceValue || 0) >= minPrice) &&
      (!Number.isFinite(maxPrice) || !maxPrice || (item.startingPriceValue || 0) <= maxPrice);
    const durationMatch =
      !duration || duration === "All" ||
      (duration === "short" && item.durationDays <= 3) ||
      (duration === "week" && item.durationDays >= 4 && item.durationDays <= 7) ||
      (duration === "long" && item.durationDays > 7);
    return textMatch && priceMatch && durationMatch;
  });
  tourResults = [...tourResults].sort((a, b) => {
    if (sort === "name") return a.title.localeCompare(b.title);
    if (sort === "duration") return a.durationDays - b.durationDays;
    if (sort === "price-low") return (a.startingPriceValue || 0) - (b.startingPriceValue || 0);
    if (sort === "price-high") return (b.startingPriceValue || 0) - (a.startingPriceValue || 0);
    return 0;
  });

  return (
    <section className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
      <h1 className="text-3xl font-extrabold text-navy-900 dark:text-white">Search travel discovery</h1>
      <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">Search shareable URLs are synchronized with all supported filters.</p>
      <form action="/search" className="mt-6 grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Keyword<input name="q" defaultValue={query} placeholder="Destination or package" className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950" /></label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Hotel city<input name="city" defaultValue={city} placeholder="Cox's Bazar" className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950" /></label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Tour destination<input name="destination" defaultValue={destination} placeholder="Sajek Valley" className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950" /></label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Category<select name="category" defaultValue={category || "All"} className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950">{["All","Beach","Hill","Heritage","Wildlife","Adventure"].map((item) => <option key={item}>{item}</option>)}</select></label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Min published estimate<input name="minPrice" type="number" min="0" defaultValue={params.minPrice} className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950" /></label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Max published estimate<input name="maxPrice" type="number" min="0" defaultValue={params.maxPrice} className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950" /></label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Duration<select name="duration" defaultValue={duration || "All"} className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950"><option value="All">All durations</option><option value="short">Up to 3 days</option><option value="week">4 to 7 days</option><option value="long">More than 7 days</option></select></label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Sort<select name="sort" defaultValue={sort} className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950"><option value="featured">Featured</option><option value="name">Name</option><option value="duration">Shortest duration</option><option value="price-low">Lowest estimate</option><option value="price-high">Highest estimate</option></select></label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Check-in<input name="checkIn" type="date" defaultValue={params.checkIn} className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950" /></label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Check-out<input name="checkOut" type="date" defaultValue={params.checkOut} className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950" /></label>
        <label className="text-xs font-bold text-slate-600 dark:text-slate-300">Travelers<input name="guests" type="number" min="1" max="20" defaultValue={params.guests || "1"} className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950" /></label>
        <div className="flex items-end gap-2"><button className="flex-1 rounded-xl bg-navy-900 px-5 py-3 text-sm font-bold text-white dark:bg-gold-500 dark:text-navy-950">Search</button><Link href="/search" className="rounded-xl border border-slate-200 px-4 py-3 text-sm font-bold dark:border-slate-700">Clear</Link></div>
      </form>

      <div className="mt-10">
        <h2 className="text-2xl font-bold text-navy-900 dark:text-white">Destinations</h2>
        {destinationResults.length ? <div className="mt-4 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">{destinationResults.map((item) => <DestinationCard key={item.id} destination={item} />)}</div> : <p role="status" className="mt-4 rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900">No destination guides match this search.</p>}
      </div>

      <div className="mt-12">
        <h2 className="text-2xl font-bold text-navy-900 dark:text-white">Tour packages</h2>
        {tourResult.error ? <p role="alert" className="mt-4 rounded-xl border border-amber-300 bg-amber-50 p-5 text-sm text-amber-950">Itinerary search is temporarily unavailable. <Link href={`/search?${new URLSearchParams(params as Record<string, string>).toString()}`} className="ml-2 font-bold underline">Retry</Link></p> : tourResults.length ? <div className="mt-4 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">{tourResults.map((tour) => <TourCard key={tour.id} tour={tour} />)}</div> : <p role="status" className="mt-4 rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900">No published tour packages match this search.</p>}
      </div>

      <div className="mt-12">
        <h2 className="text-2xl font-bold text-navy-900 dark:text-white">Hotels</h2>
        {hotelResult.error ? <p role="alert" className="mt-4 rounded-xl border border-amber-300 bg-amber-50 p-5 text-sm text-amber-950">Hotel search is temporarily unavailable. Please retry.</p> : !city ? <p role="status" className="mt-4 rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900">Enter a hotel city to search connected inventory.</p> : hotelResult.items.length ? <div className="mt-4 grid gap-5 md:grid-cols-3">{hotelResult.items.map((hotel) => <Link key={hotel.id} href={`/hotels/${hotel.id}`} className="rounded-2xl bg-white p-5 shadow-sm dark:bg-slate-900"><p className="font-bold">{hotel.name}</p><p className="mt-2 text-sm text-slate-500">{hotel.city}</p></Link>)}</div> : <p role="status" className="mt-4 rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900">No live hotels were returned for this city.</p>}
      </div>
    </section>
  );
}
