"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import type { Tour } from "../types";
import { TourCard } from "./TourCard";
import { searchDiscoveryTours } from "../lib/api";

const PAGE_SIZE = 6;

export function TourDiscovery({ tours: initialTours }: { tours: Tour[] }) {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [query, setQuery] = useState(searchParams.get("q") || "");
  const [destination, setDestination] = useState(searchParams.get("dest") || "");
  const [travelDate, setTravelDate] = useState(searchParams.get("date") || "");
  const [travelers, setTravelers] = useState(searchParams.get("travelers") || "");
  const [minBudget, setMinBudget] = useState(searchParams.get("minBudget") || "");
  const [maxBudget, setMaxBudget] = useState(searchParams.get("maxBudget") || "");
  const [category, setCategory] = useState(searchParams.get("category") || "All");
  const [difficulty, setDifficulty] = useState(searchParams.get("difficulty") || "All");
  const [duration, setDuration] = useState(searchParams.get("duration") || "All");
  const [minRating, setMinRating] = useState(searchParams.get("rating") || "0");
  const [agency, setAgency] = useState(searchParams.get("agency") || "");
  const [availableOnly, setAvailableOnly] = useState(searchParams.get("available") === "true");
  const [sort, setSort] = useState(searchParams.get("sort") || "featured");
  const [page, setPage] = useState(Number(searchParams.get("page") || "1") || 1);

  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const [tours, setTours] = useState<Tour[]>(initialTours);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      const params = new URLSearchParams();
      if (query.trim()) params.set("q", query.trim());
      if (destination.trim()) params.set("dest", destination.trim());
      if (travelDate) params.set("date", travelDate);
      if (travelers) params.set("travelers", travelers);
      if (minBudget) params.set("minBudget", minBudget);
      if (maxBudget) params.set("maxBudget", maxBudget);
      if (category !== "All") params.set("category", category);
      if (difficulty !== "All") params.set("difficulty", difficulty);
      if (duration !== "All") params.set("duration", duration);
      if (minRating !== "0") params.set("rating", minRating);
      if (agency.trim()) params.set("agency", agency.trim());
      if (availableOnly) params.set("available", "true");
      if (sort !== "featured") params.set("sort", sort);
      if (page > 1) params.set("page", String(page));
      const next = params.toString();
      router.replace(next ? `/tours?${next}` : "/tours", { scroll: false });
    }, 250);
    return () => window.clearTimeout(timeout);
  }, [
    query,
    destination,
    travelDate,
    travelers,
    minBudget,
    maxBudget,
    category,
    difficulty,
    duration,
    minRating,
    agency,
    availableOnly,
    sort,
    page,
    router,
  ]);

  const runBackendSearch = async () => {
    setLoading(true);
    setError("");
    try {
      const durationRange =
        duration === "short"
          ? { duration_max: 3 }
          : duration === "week"
            ? { duration_min: 4, duration_max: 7 }
            : duration === "long"
              ? { duration_min: 8 }
              : {};
      const res = await searchDiscoveryTours({
        q: query.trim() || undefined,
        destination: destination.trim() || undefined,
        travel_date: travelDate || undefined,
        travelers: travelers ? Number(travelers) : undefined,
        min_budget: minBudget ? Number(minBudget) : undefined,
        max_budget: maxBudget ? Number(maxBudget) : undefined,
        category: category !== "All" ? category : undefined,
        min_rating: Number(minRating) > 0 ? Number(minRating) : undefined,
        available_only: availableOnly,
        agency: agency.trim() || undefined,
        sort_by:
          sort === "price-low"
            ? "budget_low"
            : sort === "price-high"
              ? "budget_high"
              : sort === "duration"
                ? "duration_short"
                : sort === "rating"
                  ? "rating"
                  : "popular",
        page: 1,
        page_size: 50,
        ...durationRange,
      });
      setTours(res.items);
      setPage(1);
    } catch {
      setError("Could not refresh search from the marketplace server. Showing loaded results.");
    } finally {
      setLoading(false);
    }
  };

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    const destNorm = destination.trim().toLowerCase();
    const minB = minBudget ? Number(minBudget) : null;
    const maxB = maxBudget ? Number(maxBudget) : null;
    const minR = Number(minRating) || 0;

    const result = tours.filter((tour) => {
      const textMatch =
        !normalized ||
        tour.title.toLowerCase().includes(normalized) ||
        tour.destinationName.toLowerCase().includes(normalized) ||
        tour.overview.toLowerCase().includes(normalized);
      const destMatch = !destNorm || tour.destinationName.toLowerCase().includes(destNorm);
      const difficultyMatch = difficulty === "All" || tour.difficulty.toLowerCase() === difficulty.toLowerCase();
      const durationMatch =
        duration === "All" ||
        (duration === "short" && tour.durationDays <= 3) ||
        (duration === "week" && tour.durationDays >= 4 && tour.durationDays <= 7) ||
        (duration === "long" && tour.durationDays > 7);
      const priceVal = tour.startingPriceValue ?? tour.startingPriceBDT;
      const minBudgetMatch = minB === null || priceVal >= minB;
      const maxBudgetMatch = maxB === null || priceVal <= maxB;
      const ratingMatch = (tour.rating || 0) >= minR;
      const availabilityMatch = !availableOnly || tour.departureDates.length > 0;
      return (
        textMatch &&
        destMatch &&
        difficultyMatch &&
        durationMatch &&
        minBudgetMatch &&
        maxBudgetMatch &&
        ratingMatch &&
        availabilityMatch
      );
    });

    return [...result].sort((a, b) => {
      if (sort === "duration") return a.durationDays - b.durationDays;
      if (sort === "price-low") return (a.startingPriceValue || 0) - (b.startingPriceValue || 0);
      if (sort === "price-high") return (b.startingPriceValue || 0) - (a.startingPriceValue || 0);
      if (sort === "rating") return (b.rating || 0) - (a.rating || 0);
      if (sort === "name") return a.title.localeCompare(b.title);
      return 0;
    });
  }, [tours, query, destination, difficulty, duration, minBudget, maxBudget, minRating, availableOnly, sort]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginated = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const resetFilters = () => {
    setQuery("");
    setDestination("");
    setTravelDate("");
    setTravelers("");
    setMinBudget("");
    setMaxBudget("");
    setCategory("All");
    setDifficulty("All");
    setDuration("All");
    setMinRating("0");
    setAgency("");
    setAvailableOnly(false);
    setSort("featured");
    setPage(1);
    setTours(initialTours);
  };

  const filterPanel = (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Keyword search
        <input
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setPage(1);
          }}
          placeholder="Tour title or activity"
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
        />
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Destination
        <input
          value={destination}
          onChange={(e) => {
            setDestination(e.target.value);
            setPage(1);
          }}
          placeholder="e.g. Cox's Bazar, Sylhet"
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
        />
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Travel date
        <input
          type="date"
          value={travelDate}
          onChange={(e) => setTravelDate(e.target.value)}
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
        />
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Travelers
        <input
          type="number"
          min={1}
          max={50}
          value={travelers}
          onChange={(e) => setTravelers(e.target.value)}
          placeholder="e.g. 2"
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
        />
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Min budget (BDT)
        <input
          type="number"
          min={0}
          value={minBudget}
          onChange={(e) => {
            setMinBudget(e.target.value);
            setPage(1);
          }}
          placeholder="0"
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
        />
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Max budget (BDT)
        <input
          type="number"
          min={0}
          value={maxBudget}
          onChange={(e) => {
            setMaxBudget(e.target.value);
            setPage(1);
          }}
          placeholder="50000"
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
        />
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Category
        <select
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            setPage(1);
          }}
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          {["All", "Adventure", "Beach", "Cultural", "Historical", "Honeymoon", "Family", "Budget"].map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Duration
        <select
          value={duration}
          onChange={(e) => {
            setDuration(e.target.value);
            setPage(1);
          }}
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="All">All durations</option>
          <option value="short">Up to 3 days</option>
          <option value="week">4 to 7 days</option>
          <option value="long">More than 7 days</option>
        </select>
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Difficulty
        <select
          value={difficulty}
          onChange={(e) => {
            setDifficulty(e.target.value);
            setPage(1);
          }}
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          {["All", "Easy", "Moderate", "Challenging"].map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Minimum rating
        <select
          value={minRating}
          onChange={(e) => {
            setMinRating(e.target.value);
            setPage(1);
          }}
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="0">Any rating</option>
          <option value="4">4.0+ stars</option>
          <option value="4.5">4.5+ stars</option>
        </select>
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Agency / Creator
        <input
          value={agency}
          onChange={(e) => setAgency(e.target.value)}
          placeholder="Supplier name"
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-normal dark:border-slate-700 dark:bg-slate-950"
        />
      </label>
      <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
        Sort by
        <select
          value={sort}
          onChange={(e) => setSort(e.target.value)}
          className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="featured">Featured</option>
          <option value="rating">Highest Rated</option>
          <option value="duration">Shortest Duration</option>
          <option value="price-low">Lowest Published Estimate</option>
          <option value="price-high">Highest Published Estimate</option>
          <option value="name">Name (A–Z)</option>
        </select>
      </label>
    </div>
  );

  return (
    <>
      {/* Mobile Filter Drawer Trigger */}
      <div className="mt-8 flex items-center justify-between md:hidden">
        <button
          type="button"
          onClick={() => setMobileFiltersOpen((v) => !v)}
          aria-expanded={mobileFiltersOpen}
          className="rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-bold text-navy-900 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
        >
          {mobileFiltersOpen ? "Hide Filters" : "Filter & Sort Tours"}
        </button>
        <span className="text-xs text-slate-500">{filtered.length} results</span>
      </div>

      {/* Filter Container */}
      <div
        className={`mt-4 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 md:mt-10 md:block ${
          mobileFiltersOpen ? "block" : "hidden"
        }`}
      >
        {filterPanel}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3 dark:border-slate-800">
          <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={availableOnly}
              onChange={(e) => setAvailableOnly(e.target.checked)}
              className="rounded border-slate-300"
            />
            Confirmed live departure dates only
          </label>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={resetFilters}
              className="text-xs font-bold text-slate-600 underline dark:text-slate-300"
            >
              Clear filters
            </button>
            <button
              type="button"
              onClick={runBackendSearch}
              disabled={loading}
              className="rounded-xl bg-navy-900 px-4 py-2 text-xs font-bold text-white transition hover:bg-navy-800 disabled:opacity-50 dark:bg-gold-500 dark:text-navy-950"
            >
              {loading ? "Searching..." : "Search Marketplace"}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div role="alert" className="mt-6 rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs font-medium text-amber-950">
          {error}
        </div>
      )}

      {loading ? (
        <div className="mt-8 grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-3" aria-busy="true">
          {[1, 2, 3].map((idx) => (
            <div key={idx} className="h-80 animate-pulse rounded-2xl bg-slate-200 dark:bg-slate-800" />
          ))}
        </div>
      ) : paginated.length ? (
        <>
          <div className="mt-8 grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-3">
            {paginated.map((tour) => (
              <TourCard key={tour.id} tour={tour} />
            ))}
          </div>

          {totalPages > 1 && (
            <nav aria-label="Tour pagination" className="mt-10 flex items-center justify-center gap-2">
              <button
                type="button"
                disabled={safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-bold disabled:opacity-40 dark:border-slate-700"
              >
                Previous
              </button>
              <span className="px-3 text-xs font-semibold text-slate-600 dark:text-slate-300">
                Page {safePage} of {totalPages}
              </span>
              <button
                type="button"
                disabled={safePage >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-bold disabled:opacity-40 dark:border-slate-700"
              >
                Next
              </button>
            </nav>
          )}
        </>
      ) : (
        <div
          role="status"
          className="mt-8 rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300"
        >
          No published itineraries match these filters.
        </div>
      )}
    </>
  );
}
