/**
 * Multi-City Service — Feature 2 (mobile client).
 * Ordered legs, integer-paisa totals, cheapest-option optimize and
 * version history come from /multi-city.
 */
import { apiRequest } from "./apiClient";

export interface MultiCityLeg {
  id?: string;
  seq: number;
  origin: string;
  destination: string;
  depart_date: string; // YYYY-MM-DD
  transport_type: "flight" | "train" | "bus" | "launch" | "car";
  transport_price_paisa: number;
  transport_provider?: string | null;
  hotel_name?: string | null;
  hotel_price_paisa_per_night: number;
  nights: number;
  notes?: string | null;
}

export interface MultiCityTrip {
  id: string;
  user_id: string;
  title: string;
  currency: string;
  status: "draft" | "confirmed" | "cancelled";
  total_price_paisa: number;
  version_no: number;
  legs: MultiCityLeg[];
  created_at: string;
  updated_at: string;
}

export interface TransportOption {
  leg_seq: number;
  transport_type: string;
  provider: string;
  price_paisa: number;
}

export interface TripVersion {
  id: string;
  trip_id: string;
  version_no: number;
  snapshot: Record<string, unknown>;
  created_at: string;
}

export const multiCityService = {
  async createTrip(title: string, legs: MultiCityLeg[], currency = "BDT"): Promise<MultiCityTrip> {
    return apiRequest<MultiCityTrip>("/multi-city/trips", {
      method: "POST",
      body: JSON.stringify({ title, currency, legs }),
    });
  },

  async listTrips(): Promise<MultiCityTrip[]> {
    return apiRequest<MultiCityTrip[]>("/multi-city/trips");
  },

  async getTrip(tripId: string): Promise<MultiCityTrip> {
    return apiRequest<MultiCityTrip>(`/multi-city/trips/${tripId}`);
  },

  async updateTrip(
    tripId: string,
    patch: { title?: string; status?: string; legs?: MultiCityLeg[] },
  ): Promise<MultiCityTrip> {
    return apiRequest<MultiCityTrip>(`/multi-city/trips/${tripId}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    });
  },

  async optimize(tripId: string, options: TransportOption[]) {
    return apiRequest(`/multi-city/trips/${tripId}/optimize`, {
      method: "POST",
      body: JSON.stringify({ options }),
    });
  },

  async listVersions(tripId: string): Promise<TripVersion[]> {
    return apiRequest<TripVersion[]>(`/multi-city/trips/${tripId}/versions`);
  },
};
