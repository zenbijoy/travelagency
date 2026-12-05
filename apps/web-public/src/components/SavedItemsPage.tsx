"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { COMPARE_KEY, WISHLIST_KEY, getSavedItems, toggleSavedItem, type SavedDiscoveryItem } from "../lib/discovery";
import { customApiClient } from "../lib/api";
import { createSupabaseBrowserClient } from "../lib/supabase-browser";

export function SavedItemsPage({ mode }: { mode: "wishlist" | "compare" }) {
  const key = mode === "wishlist" ? WISHLIST_KEY : COMPARE_KEY;
  const [items, setItems] = useState<SavedDiscoveryItem[]>([]);
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  useEffect(() => {
    const refreshLocal = () => setItems(getSavedItems(key));
    refreshLocal();
    window.addEventListener("shopnojatra:saved-items", refreshLocal);

    async function syncBackendWishlist() {
      if (mode !== "wishlist") return;
      try {
        const supabase = createSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        if (!data.session) return;
        setIsAuthenticated(true);
        const res = await customApiClient.discovery.listWishlist();
        if (res.data && res.data.length > 0) {
          const mapped: SavedDiscoveryItem[] = res.data.map((entry) =>
            entry.item_kind === "destination"
              ? {
                  kind: "destination",
                  id: entry.item_id,
                  title: entry.title,
                  subtitle: entry.subtitle || "",
                  href: entry.href,
                  image: entry.image || "/images/hotel-placeholder.svg",
                  category: String(entry.metadata_json?.category || "Destination"),
                  division: String(entry.metadata_json?.division || "Bangladesh"),
                }
              : {
                  kind: "tour",
                  id: entry.item_id,
                  title: entry.title,
                  subtitle: entry.subtitle || "",
                  href: entry.href,
                  image: entry.image || "/images/hotel-placeholder.svg",
                  destination: String(entry.metadata_json?.destination || ""),
                  durationDays: Number(entry.metadata_json?.durationDays || 3),
                  difficulty: "Moderate",
                  inclusions: [],
                },
          );
          setItems(mapped);
        }
      } catch {
        // Keep local items if backend is unavailable
      }
    }
    syncBackendWishlist();

    return () => window.removeEventListener("shopnojatra:saved-items", refreshLocal);
  }, [key, mode]);

  const remove = async (item: SavedDiscoveryItem) => {
    toggleSavedItem(key, item);
    if (mode === "wishlist" && isAuthenticated) {
      try {
        await customApiClient.discovery.removeWishlistItem(item.kind, item.id);
        setItems((prev) => prev.filter((x) => !(x.kind === item.kind && x.id === item.id)));
      } catch {
        // Keep UI consistent
      }
    }
  };

  return (
    <section className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-navy-900 dark:text-white">
            {mode === "wishlist" ? (isAuthenticated ? "Your Saved Wishlist" : "Your Guest Wishlist") : "Compare Selection"}
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-slate-600 dark:text-slate-300">
            {mode === "wishlist"
              ? isAuthenticated
                ? "Synchronized with your ShopnoJatra account."
                : "Saved in this browser. Sign in to persist your wishlist across devices."
              : "Comparison uses only fields supplied by the destination guide or itinerary listing. Missing values remain unavailable."}
          </p>
        </div>
        {mode === "wishlist" && !isAuthenticated && (
          <Link
            href="/auth/login?next=/wishlist"
            className="rounded-xl bg-navy-900 px-4 py-2.5 text-xs font-bold text-white dark:bg-gold-500 dark:text-navy-950"
          >
            Sign In to Sync
          </Link>
        )}
      </div>

      {items.length === 0 ? (
        <div role="status" className="mt-8 rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900">
          No items selected. Browse <Link href="/destinations" className="font-bold underline">destinations</Link> or <Link href="/tours" className="font-bold underline">tour packages</Link>.
        </div>
      ) : mode === "wishlist" ? (
        <div className="mt-8 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => (
            <article key={`${item.kind}-${item.id}`} className="overflow-hidden rounded-2xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
              <div className="relative aspect-[16/9]">
                <Image src={item.image} alt="" fill sizes="(max-width: 768px) 100vw, 33vw" className="object-cover" />
              </div>
              <div className="p-5">
                <p className="text-xs font-bold uppercase text-gold-600">{item.kind}</p>
                <h2 className="mt-1 font-heading text-lg font-bold text-navy-900 dark:text-white">{item.title}</h2>
                <p className="mt-2 line-clamp-2 text-sm text-slate-600 dark:text-slate-300">{item.subtitle}</p>
                <div className="mt-4 flex gap-2">
                  <Link href={item.href} className="rounded-lg bg-navy-900 px-4 py-2 text-xs font-bold text-white dark:bg-gold-500 dark:text-navy-950">View</Link>
                  <button type="button" onClick={() => remove(item)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-bold dark:border-slate-700">Remove</button>
                </div>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="mt-8 grid gap-4 md:grid-cols-2">
          {items.map((item) => (
            <article key={`${item.kind}-${item.id}`} className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <p className="text-xs font-bold uppercase text-gold-600">{item.kind}</p>
              <h2 className="mt-1 font-heading text-xl font-bold text-navy-900 dark:text-white">{item.title}</h2>
              <dl className="mt-4 grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
                {item.kind === "destination" ? (
                  <>
                    <div><dt className="text-slate-500">Country</dt><dd className="font-semibold">Bangladesh</dd></div>
                    <div><dt className="text-slate-500">Region</dt><dd className="font-semibold">{item.division}</dd></div>
                    <div><dt className="text-slate-500">Category</dt><dd className="font-semibold">{item.category}</dd></div>
                  </>
                ) : (
                  <>
                    <div><dt className="text-slate-500">Destination</dt><dd className="font-semibold">{item.destination}</dd></div>
                    <div><dt className="text-slate-500">Duration</dt><dd className="font-semibold">{item.durationDays} days</dd></div>
                    <div><dt className="text-slate-500">Published estimate</dt><dd className="font-semibold">{item.priceLabel || "Unavailable"}</dd></div>
                    <div><dt className="text-slate-500">Difficulty</dt><dd className="font-semibold">{item.difficulty || "Unavailable"}</dd></div>
                    <div className="sm:col-span-2"><dt className="text-slate-500">Highlights / inclusions</dt><dd className="mt-1 font-semibold">{item.inclusions.length ? item.inclusions.join(", ") : "Unavailable"}</dd></div>
                  </>
                )}
              </dl>
              <div className="mt-5 flex gap-2">
                <Link href={item.href} className="rounded-lg bg-navy-900 px-4 py-2 text-xs font-bold text-white dark:bg-gold-500 dark:text-navy-950">View</Link>
                <button type="button" onClick={() => remove(item)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-bold dark:border-slate-700">Remove</button>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
