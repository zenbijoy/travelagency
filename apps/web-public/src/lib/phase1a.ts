/**
 * Phase 1a customer tools (features 1-7) — web-public client.
 * Thin typed wrappers over the FastAPI /api/v1 endpoints, reusing the
 * shared ShopnoJatraClient from apps/web-public/src/lib/api.ts.
 * Money is integer paisa; forecasts are estimates with a disclaimer.
 */
import { customApiClient } from "./api";

export interface PriceForecast {
  route_key: string;
  travel_date: string;
  current_price_paisa: number;
  estimated_price_paisa: number | null;
  lower_bound_paisa: number | null;
  upper_bound_paisa: number | null;
  moving_average_paisa: number | null;
  seasonal_baseline_paisa: number | null;
  median_price_paisa: number | null;
  samples_used: number;
  verdict: "WAIT" | "STABLE" | "BUY_NOW" | "insufficient_data";
  confidence: "none" | "low" | "medium";
  disclaimer: string;
}

export interface PackingList {
  id: string;
  destination: string;
  start_date: string;
  end_date: string;
  source_kind: "forecast" | "climate";
  forecast_status: "ok" | "blocked_no_provider" | "climate_only";
  weather_snapshot: Record<string, unknown>;
  items: {
    id: string;
    name: string;
    category: string;
    required: boolean;
    checked: boolean;
    reason: string | null;
  }[];
}

export interface ProviderStatus {
  configured: boolean;
  status: "BLOCKED" | "MOCK_ONLY" | "LIVE";
  provider: string | null;
  reason: string;
  mock_available: boolean;
}

export const formatPaisaBDT = (paisa: number | null | undefined): string => {
  if (paisa === null || paisa === undefined) return "—";
  return `৳${(paisa / 100).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
};

export const phase1aClient = {
  async getPriceForecast(
    routeKey: string,
    travelDate: string,
    currentPricePaisa: number,
  ): Promise<PriceForecast> {
    return customApiClient.request<PriceForecast>("/api/v1/price-watch/forecast", {
      params: {
        route_key: routeKey,
        travel_date: travelDate,
        current_price_paisa: currentPricePaisa,
      },
    });
  },

  async getLiveProviderStatus(): Promise<ProviderStatus> {
    return customApiClient.request<ProviderStatus>("/api/v1/live-trips/provider-status");
  },

  async generatePackingList(input: {
    destination: string;
    start_date: string;
    end_date: string;
    use_forecast?: boolean;
  }): Promise<PackingList> {
    return customApiClient.request<PackingList>("/api/v1/packing-lists/generate", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  async getTripSummary(tripRef: string) {
    return customApiClient.request(`/api/v1/trip-expenses/trips/${encodeURIComponent(tripRef)}/summary`);
  },
};
