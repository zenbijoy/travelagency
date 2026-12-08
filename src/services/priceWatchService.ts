/**
 * Price Watch Service — Feature 1 (mobile client).
 * Uses the new /price-watch endpoints: snapshot ingest, the honest
 * moving-average / seasonal-baseline forecast, on-demand evaluation and
 * the evaluation trail. Money is integer paisa throughout; the forecast
 * is an estimate and the UI must always show its disclaimer.
 */
import { apiRequest } from "./apiClient";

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

export interface AlertEvaluation {
  id: string;
  alert_id: string;
  evaluated_at: string;
  snapshot_price_paisa: number;
  median_price_paisa: number | null;
  rule_triggered: string;
  triggered: boolean;
  suppressed: boolean;
  suppress_reason: "none" | "cooldown" | "duplicate" | "quiet_hours";
  notified_at: string | null;
}

export const formatPaisaBDT = (paisa: number | null | undefined): string => {
  if (paisa === null || paisa === undefined) return "—";
  return `৳${(paisa / 100).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
};

export const priceWatchService = {
  async recordSnapshot(routeKey: string, travelDate: string, lowestPricePaisa: number) {
    return apiRequest("/price-watch/snapshots", {
      method: "POST",
      body: JSON.stringify({
        route_key: routeKey,
        travel_date: travelDate,
        lowest_price_paisa: lowestPricePaisa,
      }),
    });
  },

  async getForecast(
    routeKey: string,
    travelDate: string,
    currentPricePaisa: number,
  ): Promise<PriceForecast> {
    return apiRequest<PriceForecast>("/price-watch/forecast", {
      params: {
        route_key: routeKey,
        travel_date: travelDate,
        current_price_paisa: currentPricePaisa,
      },
    });
  },

  async evaluateAlert(
    alertId: string,
    currentPricePaisa: number,
  ): Promise<{ evaluation: AlertEvaluation; notification_queued: boolean; message: string }> {
    return apiRequest("/price-watch/alerts/" + alertId + "/evaluate", {
      method: "POST",
      body: JSON.stringify({ current_price_paisa: currentPricePaisa }),
    });
  },

  async listEvaluations(alertId: string): Promise<AlertEvaluation[]> {
    return apiRequest<AlertEvaluation[]>(`/price-watch/alerts/${alertId}/evaluations`);
  },
};
