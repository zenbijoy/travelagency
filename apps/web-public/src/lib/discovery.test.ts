import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  COMPARE_KEY,
  WISHLIST_KEY,
  getSavedItems,
  toggleSavedItem,
  type SavedDiscoveryItem,
} from "./discovery";

const destination: SavedDiscoveryItem = {
  kind: "destination",
  id: "dest-1",
  title: "Cox's Bazar",
  subtitle: "Editorial guide",
  href: "/destinations/coxs-bazar",
  image: "/images/coxs-bazar.jpg",
  category: "Beach",
  division: "Chittagong",
};

beforeEach(() => {
  vi.stubGlobal("window", {
    localStorage: (() => {
      const values = new Map<string, string>();
      return {
        getItem: (key: string) => values.get(key) || null,
        setItem: (key: string, value: string) => values.set(key, value),
      };
    })(),
    dispatchEvent: vi.fn(),
  });
});

describe("local-only discovery saves", () => {
  it("adds and removes a guest wishlist item", () => {
    expect(toggleSavedItem(WISHLIST_KEY, destination)).toBe(true);
    expect(getSavedItems(WISHLIST_KEY)).toHaveLength(1);
    expect(toggleSavedItem(WISHLIST_KEY, destination)).toBe(false);
    expect(getSavedItems(WISHLIST_KEY)).toHaveLength(0);
  });

  it("does not add duplicate comparison items", () => {
    toggleSavedItem(COMPARE_KEY, destination);
    toggleSavedItem(COMPARE_KEY, destination);
    expect(getSavedItems(COMPARE_KEY)).toHaveLength(0);
  });
});
