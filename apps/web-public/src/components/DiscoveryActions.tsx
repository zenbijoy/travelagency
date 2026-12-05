"use client";

import { useEffect, useState } from "react";
import { COMPARE_KEY, WISHLIST_KEY, getSavedItems, toggleSavedItem, type SavedDiscoveryItem } from "../lib/discovery";
import { customApiClient } from "../lib/api";
import { createSupabaseBrowserClient } from "../lib/supabase-browser";

export function DiscoveryActions({
  item,
  compare = true,
  compact = false,
}: {
  item: SavedDiscoveryItem;
  compare?: boolean;
  compact?: boolean;
}) {
  const [wishlist, setWishlist] = useState(false);
  const [compared, setCompared] = useState(false);

  useEffect(() => {
    const refresh = () => {
      setWishlist(getSavedItems(WISHLIST_KEY).some((entry) => entry.kind === item.kind && entry.id === item.id));
      setCompared(getSavedItems(COMPARE_KEY).some((entry) => entry.kind === item.kind && entry.id === item.id));
    };
    refresh();
    window.addEventListener("shopnojatra:saved-items", refresh);
    return () => window.removeEventListener("shopnojatra:saved-items", refresh);
  }, [item.kind, item.id]);

  const handleToggleWishlist = async () => {
    const nowSaved = toggleSavedItem(WISHLIST_KEY, item);
    setWishlist(nowSaved);

    try {
      const supabase = createSupabaseBrowserClient();
      const { data } = await supabase.auth.getSession();
      if (!data.session) return;

      if (nowSaved) {
        await customApiClient.discovery.addWishlistItem({
          item_kind: item.kind,
          item_id: item.id,
          title: item.title,
          subtitle: item.subtitle,
          href: item.href,
          image: item.image,
          metadata:
            item.kind === "destination"
              ? { category: item.category, division: item.division }
              : { destination: item.destination, durationDays: item.durationDays },
        });
      } else {
        await customApiClient.discovery.removeWishlistItem(item.kind, item.id);
      }
    } catch {
      // Local state remains responsive if backend sync fails
    }
  };

  return (
    <div className={`flex items-center gap-2 ${compact ? "" : "justify-end"}`}>
      <button
        type="button"
        aria-pressed={wishlist}
        aria-label={wishlist ? `Remove ${item.title} from wishlist` : `Save ${item.title} to wishlist`}
        onClick={handleToggleWishlist}
        className={`rounded-lg border px-2.5 py-2 text-xs font-bold transition ${
          wishlist
            ? "border-rose-300 bg-rose-50 text-rose-700"
            : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
        }`}
      >
        {wishlist ? "Saved" : "Save"}
      </button>
      {compare && (
        <button
          type="button"
          aria-pressed={compared}
          aria-label={compared ? `Remove ${item.title} from comparison` : `Add ${item.title} to comparison`}
          onClick={() => setCompared(toggleSavedItem(COMPARE_KEY, item, 4))}
          className={`rounded-lg border px-2.5 py-2 text-xs font-bold transition ${
            compared
              ? "border-gold-400 bg-gold-50 text-gold-800"
              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          }`}
        >
          {compared ? "Selected" : "Compare"}
        </button>
      )}
    </div>
  );
}
