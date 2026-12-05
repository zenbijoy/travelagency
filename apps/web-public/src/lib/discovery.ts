import type { Destination, Tour } from "../types";

export type SavedDiscoveryItem =
  | {
      kind: "destination";
      id: string;
      title: string;
      subtitle: string;
      href: string;
      image: string;
      category: string;
      division: string;
    }
  | {
      kind: "tour";
      id: string;
      title: string;
      subtitle: string;
      href: string;
      image: string;
      destination: string;
      durationDays: number;
      priceLabel?: string;
      difficulty: string;
      inclusions: string[];
    };

export const WISHLIST_KEY = "shopnojatra:wishlist";
export const COMPARE_KEY = "shopnojatra:compare";

function readList(key: string): SavedDiscoveryItem[] {
  if (typeof window === "undefined") return [];
  try {
    const value = JSON.parse(window.localStorage.getItem(key) || "[]");
    return Array.isArray(value) ? (value as SavedDiscoveryItem[]) : [];
  } catch {
    return [];
  }
}

function writeList(key: string, items: SavedDiscoveryItem[]) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(key, JSON.stringify(items));
  window.dispatchEvent(new Event("shopnojatra:saved-items"));
}

export function getSavedItems(key: typeof WISHLIST_KEY | typeof COMPARE_KEY) {
  return readList(key);
}

export function toggleSavedItem(
  key: typeof WISHLIST_KEY | typeof COMPARE_KEY,
  item: SavedDiscoveryItem,
  limit = 100,
) {
  const current = readList(key);
  const exists = current.some((entry) => entry.kind === item.kind && entry.id === item.id);
  const next = exists
    ? current.filter((entry) => !(entry.kind === item.kind && entry.id === item.id))
    : [...current, item].slice(-limit);
  writeList(key, next);
  return !exists;
}

export function destinationToSavedItem(destination: Destination): SavedDiscoveryItem {
  return {
    kind: "destination",
    id: destination.id,
    title: destination.name,
    subtitle: destination.tagline,
    href: `/destinations/${destination.slug}`,
    image: destination.heroImage,
    category: destination.category,
    division: destination.division,
  };
}

export function tourToSavedItem(tour: Tour): SavedDiscoveryItem {
  const price =
    (tour.startingPriceValue || 0) > 0
      ? `${tour.priceCurrency || "BDT"} ${(tour.startingPriceValue || 0).toLocaleString()}`
      : undefined;
  return {
    kind: "tour",
    id: tour.id,
    title: tour.title,
    subtitle: tour.subtitle,
    href: `/tours/${tour.slug}`,
    image: tour.heroImage,
    destination: tour.destinationName,
    durationDays: tour.durationDays,
    priceLabel: price,
    difficulty: tour.difficulty,
    inclusions: tour.inclusions,
  };
}
