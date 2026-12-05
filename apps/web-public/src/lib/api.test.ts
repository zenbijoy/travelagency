import { afterEach, describe, expect, it, vi } from "vitest";
import { customApiClient, getDestinations, searchFlights, searchHotels, submitBooking } from "./api";
import { serializeJsonLd } from "./seo";

describe("public travel API adapter", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("loads destinations from backend discovery API without mock fallback", async () => {
    vi.spyOn(customApiClient.discovery, "listDestinations").mockResolvedValue({
      success: true,
      message: "ok",
      data: {
        items: [
          {
            id: "dest-1",
            slug: "coxs-bazar",
            name: "Cox's Bazar",
            bengali_name: "কক্সবাজার",
            country: "Bangladesh",
            tagline: "Longest sea beach",
            division: "Chittagong",
            category: "Beach",
            categories: ["Beach"],
            hero_image: "https://example.com/img.jpg",
            gallery: [],
            overview: "Overview",
            best_time_to_visit: "Nov-Mar",
            estimated_budget_min: 5000,
            estimated_budget_max: 15000,
            currency: "BDT",
            highlights: [],
            top_attractions: [],
            activities: [],
            is_featured: true,
            is_popular: true,
            is_trending: true,
            popularity_score: 95,
          },
        ],
        total: 1,
        page: 1,
        page_size: 50,
        total_pages: 1,
        has_next: false,
        has_prev: false,
        facets: {
          countries: ["Bangladesh"],
          divisions: ["Chittagong"],
          categories: ["Beach"],
        },
      },
    });

    const destinations = await getDestinations();
    expect(destinations).toHaveLength(1);
    expect(destinations[0].slug).toBe("coxs-bazar");
  });

  it("returns empty array when destinations API is unavailable instead of hardcoded mock data", async () => {
    vi.spyOn(customApiClient.discovery, "listDestinations").mockRejectedValue(new Error("Network down"));
    await expect(getDestinations()).resolves.toEqual([]);
  });

  it("does not fabricate flight inventory", async () => {
    await expect(searchFlights()).resolves.toEqual([]);
  });

  it("does not fabricate hotel inventory without a city", async () => {
    await expect(searchHotels()).resolves.toEqual([]);
  });

  it("requires a server-generated quoteId before submitting checkout", async () => {
    await expect(
      submitBooking({
        productType: "hotel",
        productId: "hotel-1",
        productTitle: "Example Hotel",
        destinationCity: "Dhaka",
        startDate: "2026-12-05",
        guestsCount: 1,
        passengers: [],
        paymentMethod: "bkash",
        subtotalBDT: 100,
        discountBDT: 0,
        vatTaxBDT: 0,
        totalBDT: 100,
      }),
    ).rejects.toThrow("quoteId");
  });

  it("escapes script tags in structured data", () => {
    expect(serializeJsonLd({ name: "</script><script>alert(1)</script>" })).not.toContain(
      "</script>",
    );
  });
});
