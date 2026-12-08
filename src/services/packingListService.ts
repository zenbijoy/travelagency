/**
 * Packing List Service — Feature 7 (mobile client).
 * Forecast and climate are kept separate: a list records its source_kind,
 * and when no live weather provider is configured the API honestly
 * reports forecast_status "blocked_no_provider" with a climate list.
 */
import { apiRequest } from "./apiClient";

export interface PackingItem {
  id: string;
  list_id: string;
  name: string;
  category: "clothing" | "rain" | "health" | "documents" | "gear";
  required: boolean;
  checked: boolean;
  reason: string | null;
}

export interface PackingList {
  id: string;
  user_id: string;
  trip_ref: string | null;
  destination: string;
  start_date: string;
  end_date: string;
  source_kind: "forecast" | "climate";
  forecast_status: "ok" | "blocked_no_provider" | "climate_only";
  weather_snapshot: Record<string, unknown>;
  items: PackingItem[];
  created_at: string;
}

export const packingListService = {
  async generate(input: {
    destination: string;
    start_date: string;
    end_date: string;
    trip_ref?: string;
    use_forecast?: boolean;
  }): Promise<PackingList> {
    return apiRequest<PackingList>("/packing-lists/generate", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  async getList(listId: string): Promise<PackingList> {
    return apiRequest<PackingList>(`/packing-lists/${listId}`);
  },

  async setChecked(listId: string, itemId: string, checked: boolean): Promise<PackingItem> {
    return apiRequest<PackingItem>(`/packing-lists/${listId}/items/${itemId}`, {
      method: "PATCH",
      body: JSON.stringify({ checked }),
    });
  },
};
