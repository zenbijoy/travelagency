"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import type { Destination } from "../types";
import { DestinationCard } from "./DestinationCard";

const DESTINATION_CATEGORIES = [
  "All",
  "Beach",
  "Mountain",
  "Adventure",
  "Cultural",
  "Historical",
  "Honeymoon",
  "Family",
  "Budget",
  "Hill",
  "Wildlife",
  "Heritage",
];

const PAGE_SIZE = 6;

export function DestinationDiscovery({ destinations }: { destinations: Destination[] }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [query, setQuery] = useState(searchParams.get("q") || "");
  const [category, setCategory] = useState(searchParams.get("category") || "All");
  const [country, setCountry] = useState(searchParams.get("country") || "All");
  const [division, setDivision] = useState(searchParams.get("division") || "All");
  const [spotlight, setSpotlight] = useState<"all" | "featured" | "popular" | "trending">(
    (searchParams.get("spotlight") as "all" | "featured" | "popular" | "trending") || "all",
  );
  const [sortBy, setSortBy] = useState(searchParams.get("sort") || "popular");
  const [page, setPage] = useState(Number(searchParams.get("page") || "1") || 1);

  const countries = useMemo(
    () => ["All", ...Array.from(new Set(destinations.map((item) => item.country || "Bangladesh")))],
    [destinations],
  );
  const divisions = useMemo(
    () => ["All", ...Array.from(new Set(destinations.map((item) => item.division)))],
    [destinations],
  );

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      const params = new URLSearchParams();
      if (query.trim()) params.set("q", query.trim());
      if (category !== "All") params.set("category", category);
      if (country !== "All") params.set("country", country);
      if (division !== "All") params.set("division", division);
      if (spotlight !== "all") params.set("spotlight", spotlight);
      if (sortBy !== "popular") params.set("sort", sortBy);
      if (page > 1) params.set("page", String(page));
      const next = params.toString();
      router.replace(next ? `/destinations?${next}` : "/destinations", { scroll: false });
    }, 220);
    return () => window.clearTimeout(timeout);
  }, [query, category, country, division, spotlight, sortBy, page, router]);

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    const list = destinations.filter((destination) => {
      const cats = [destination.category, ...(destination.categories || [])].map((c) => c.toLowerCase());
      const matchesCategory = category === "All" || cats.includes(category.toLowerCase());
      const matchesCountry =
        country === "All" || (destination.country || "Bangladesh").toLowerCase() === country.toLowerCase();
      const matchesDivision = division === "All" || destination.division === division;
      const matchesSpotlight =
        spotlight === "all" ||
        (spotlight === "featured" && Boolean(destination.featured)) ||
        (spotlight === "popular" && (Boolean(destination.isPopular) || destination.featured)) ||
        (spotlight === "trending" && (Boolean(destination.isTrending) || Boolean(destination.trendingRank)));
      const matchesText =
        !normalized ||
        destination.name.toLowerCase().includes(normalized) ||
        destination.tagline.toLowerCase().includes(normalized) ||
        destination.division.toLowerCase().includes(normalized) ||
        (destination.country || "Bangladesh").toLowerCase().includes(normalized);
      return matchesCategory && matchesCountry && matchesDivision && matchesSpotlight && matchesText;
    });

    return [...list].sort((a, b) => {
      if (sortBy === "trending") {
        return (a.trendingRank || 999) - (b.trendingRank || 999);
      }
      if (sortBy === "budget_low") {
        return (a.estimatedBudgetMin ?? a.startingPriceBDT) - (b.estimatedBudgetMin ?? b.startingPriceBDT);
      }
      if (sortBy === "budget_high") {
        return (b.estimatedBudgetMax ?? b.startingPriceBDT) - (a.estimatedBudgetMax ?? a.startingPriceBDT);
      }
      if (sortBy === "name") {
        return a.name.localeCompare(b.name);
      }
      return (b.featured ? 1 : 0) - (a.featured ? 1 : 0);
    });
  }, [destinations, query, category, country, division, spotlight, sortBy]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginated = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const resetFilters = () => {
    setQuery("");
    setCategory("All");
    setCountry("All");
    setDivision("All");
    setSpotlight("all");
    setSortBy("popular");
    setPage(1);
  };

  return (
    <>
      {/* Spotlight Pills: All / Featured / Popular / Trending */}
      <div className="mt-8 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Destination collections">
          {[
            { id: "all", label: "All Destinations" },
            { id: "featured", label: "Featured" },
            { id: "popular", label: "Popular" },
            { id: "trending", label: "Trending" },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={spotlight === tab.id}
              onClick={() => {
                setSpotlight(tab.id as typeof spotlight);
                setPage(1);
              }}
              className={`rounded-full px-4 py-2 text-xs font-bold transition ${
                spotlight === tab.id
                  ? "bg-navy-900 text-white dark:bg-gold-500 dark:text-navy-950"
                  : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <Link
          href="/planner"
          className="rounded-xl bg-gold-500 px-4 py-2.5 text-xs font-extrabold text-navy-950 shadow-sm transition hover:bg-gold-400"
        >
          Open AI Smart Trip Planner
        </Link>
      </div>

      {/* Category Chips */}
      <div className="mt-4 flex flex-wrap gap-2" aria-label="Destination categories">
        {DESTINATION_CATEGORIES.map((cat) => (
          <button
            key={cat}
            type="button"
            onClick={() => {
              setCategory(cat);
              setPage(1);
            }}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              category.toLowerCase() === cat.toLowerCase()
                ? "bg-navy-900/10 text-navy-900 ring-1 ring-navy-900 dark:bg-gold-500/20 dark:text-gold-300 dark:ring-gold-400"
                : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50 dark:bg-slate-900 dark:text-slate-300 dark:ring-slate-800"
            }`}
          >
            {cat}
          </button>
        ))}
      </div>

      {/* Filter Bar */}
      <div className="mt-6 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Search destination or region
            <input
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setPage(1);
              }}
              placeholder="Name, region, or division"
              className="mt-2 w-full rounded-xl border border-slate-200 px-4 py-3 text-sm font-normal text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
            />
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Country
            <select
              value={country}
              onChange={(event) => {
                setCountry(event.target.value);
                setPage(1);
              }}
              className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              {countries.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            City / Division
            <select
              value={division}
              onChange={(event) => {
                setDivision(event.target.value);
                setPage(1);
              }}
              className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              {divisions.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label className="text-xs font-bold text-slate-600 dark:text-slate-300">
            Sort by
            <select
              value={sortBy}
              onChange={(event) => {
                setSortBy(event.target.value);
                setPage(1);
              }}
              className="mt-2 w-full rounded-xl border border-slate-200 px-3 py-3 text-sm dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="popular">Most Popular</option>
              <option value="trending">Trending Rank</option>
              <option value="budget_low">Estimated Budget: Low to High</option>
              <option value="budget_high">Estimated Budget: High to Low</option>
              <option value="name">Alphabetical (A–Z)</option>
            </select>
          </label>
        </div>
        <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
          <span>
            Showing {paginated.length} of {filtered.length} destinations
          </span>
          <button
            type="button"
            onClick={resetFilters}
            className="font-bold text-navy-900 underline dark:text-gold-400"
          >
            Clear filters
          </button>
        </div>
      </div>

      {paginated.length ? (
        <>
          <div className="mt-8 grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-3">
            {paginated.map((destination) => (
              <DestinationCard key={destination.id} destination={destination} />
            ))}
          </div>

          {totalPages > 1 && (
            <nav aria-label="Destination pagination" className="mt-10 flex items-center justify-center gap-2">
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
          No destination guides match these filters.
        </div>
      )}
    </>
  );
}
