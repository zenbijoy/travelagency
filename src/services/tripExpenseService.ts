/**
 * Trip Expense Service — Feature 6 (mobile client).
 * Integer minor units + Decimal server math; the FX rate is frozen at the
 * moment an expense is created, so old expenses never change value when
 * the rate moves. Amounts are displayed from integer paisa only.
 */
import { apiRequest } from "./apiClient";

export interface ExchangeRate {
  id: string;
  currency: string;
  rate_bdt_per_unit: string;
  source: string;
  captured_at: string;
}

export interface TripExpense {
  id: string;
  trip_ref: string;
  category: string;
  amount_minor: number;
  currency: string;
  rate_snapshot_id: string | null;
  amount_bdt_paisa: number;
  paid_by: string;
  note: string | null;
  spent_on: string;
}

export interface ExpenseSplit {
  expense_id: string;
  member: string;
  share_minor: number;
  share_bdt_paisa: number;
}

export interface Settlement {
  id: string;
  trip_ref: string;
  from_member: string;
  to_member: string;
  amount_bdt_paisa: number;
  status: string;
}

export interface TripSummary {
  trip_ref: string;
  total_bdt_paisa: number;
  by_category_bdt_paisa: Record<string, number>;
  expense_count: number;
  members: string[];
  settlements: Settlement[];
}

export const formatPaisaBDT = (paisa: number): string =>
  `৳${(paisa / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

export const tripExpenseService = {
  async saveRate(currency: string, rateBdtPerUnit: string, source = "manual"): Promise<ExchangeRate> {
    return apiRequest<ExchangeRate>("/trip-expenses/rates", {
      method: "POST",
      body: JSON.stringify({ currency, rate_bdt_per_unit: rateBdtPerUnit, source }),
    });
  },

  async latestRate(currency: string): Promise<ExchangeRate> {
    return apiRequest<ExchangeRate>("/trip-expenses/rates/latest", { params: { currency } });
  },

  async createExpense(input: {
    trip_ref: string;
    category: string;
    amount_minor: number;
    currency: string;
    paid_by: string;
    note?: string;
    spent_on: string;
  }): Promise<TripExpense> {
    return apiRequest<TripExpense>("/trip-expenses/expenses", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  async listExpenses(tripRef: string): Promise<TripExpense[]> {
    return apiRequest<TripExpense[]>(`/trip-expenses/trips/${encodeURIComponent(tripRef)}/expenses`);
  },

  async splitExpense(
    expenseId: string,
    members: string[],
    mode: "equal" | "percent" = "equal",
    percents?: number[],
  ): Promise<ExpenseSplit[]> {
    return apiRequest<ExpenseSplit[]>(`/trip-expenses/expenses/${expenseId}/split`, {
      method: "POST",
      body: JSON.stringify({ members, mode, percents }),
    });
  },

  async getSummary(tripRef: string): Promise<TripSummary> {
    return apiRequest<TripSummary>(`/trip-expenses/trips/${encodeURIComponent(tripRef)}/summary`);
  },
};
