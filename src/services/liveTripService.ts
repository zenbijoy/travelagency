/**
 * Live Trip Service — Feature 3 (mobile client).
 * No live flight provider is configured: provider-status reports BLOCKED
 * and only mock polls are possible. Mock data is always labelled as mock
 * in the UI; gate / status is never shown as real.
 */
import { apiRequest } from "./apiClient";

export interface ProviderStatus {
  configured: boolean;
  status: "BLOCKED" | "MOCK_ONLY" | "LIVE";
  provider: string | null;
  reason: string;
  mock_available: boolean;
}

export interface LiveTripSubscription {
  id: string;
  user_id: string;
  trip_ref: string | null;
  flight_number: string;
  depart_date: string;
  provider: string;
  status: string;
  last_polled_at: string | null;
}

export interface LiveTripEvent {
  id: string;
  subscription_id: string;
  event_key: string;
  event_type: string;
  occurred_at: string;
  payload: Record<string, unknown>;
  is_mock: boolean;
}

export interface PollResult {
  subscription_id: string;
  provider: string;
  is_mock: boolean;
  events_new: number;
  events_total: number;
  notifications: { event_type: string; title: string; flight_number: string; detail: unknown; is_mock: boolean }[];
  latest_status: Record<string, unknown> | null;
}

export const liveTripService = {
  async getProviderStatus(): Promise<ProviderStatus> {
    return apiRequest<ProviderStatus>("/live-trips/provider-status");
  },

  async subscribe(
    flightNumber: string,
    departDate: string,
    tripRef?: string,
  ): Promise<LiveTripSubscription> {
    return apiRequest<LiveTripSubscription>("/live-trips/subscriptions", {
      method: "POST",
      body: JSON.stringify({
        flight_number: flightNumber,
        depart_date: departDate,
        trip_ref: tripRef ?? null,
        provider: "mock",
      }),
    });
  },

  async poll(subscriptionId: string): Promise<PollResult> {
    return apiRequest<PollResult>(`/live-trips/subscriptions/${subscriptionId}/poll`, {
      method: "POST",
    });
  },

  async listEvents(subscriptionId: string): Promise<LiveTripEvent[]> {
    return apiRequest<LiveTripEvent[]>(`/live-trips/subscriptions/${subscriptionId}/events`);
  },
};
