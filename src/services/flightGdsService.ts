/**
 * Flight GDS Integration Service (Amadeus & Travelport GDS).
 * Eliminates static simulated catalog fallbacks by executing live API queries
 * to backend /flights/gds/search and issuing authentic 6-character IATA PNRs.
 */

import { apiClient } from "./apiClient";

export interface FlightGdsSegment {
  carrier_code: string;
  airline_name: string;
  flight_number: string;
  aircraft: string;
  origin_iata: string;
  destination_iata: string;
  departure_time: string;
  arrival_time: string;
  duration_text: string;
  cabin_class: string;
  baggage_allowance?: string;
}

export interface FlightGdsOffer {
  id: string;
  gds_provider: string; // amadeus | travelport | database
  airline_code: string;
  airline_name: string;
  flight_number: string;
  origin_iata: string;
  destination_iata: string;
  departure_time: string;
  arrival_time: string;
  duration_text: string;
  stops: number;
  cabin_class: string;
  seats_available: number;
  base_fare_bdt: number;
  tax_bdt: number;
  total_fare_bdt: number;
  currency: string;
  is_refundable: boolean;
  segments: FlightGdsSegment[];
  raw_offer?: any;
}

export interface GdsPassengerInput {
  first_name: string;
  last_name: string;
  email?: string;
  phone?: string;
  passenger_type?: string;
  date_of_birth?: string;
  gender?: string;
  passport_number?: string;
  seat_preference?: string;
}

export interface FlightGdsBookRequest {
  offer_id: string;
  gds_provider?: string;
  passengers: GdsPassengerInput[];
  contact_email: string;
  contact_phone: string;
  cabin_class?: string;
  airline_code?: string;
  airline_name?: string;
  flight_number?: string;
  origin_iata?: string;
  destination_iata?: string;
  offer_data?: any;
}

export interface FlightGdsBookingResponse {
  id: string;
  booking_id: string;
  pnr_code: string;
  gds_provider: string;
  gds_order_id?: string;
  airline_code: string;
  airline_name: string;
  flight_number: string;
  origin_iata: string;
  destination_iata: string;
  departure_time: string;
  arrival_time: string;
  cabin_class: string;
  ticket_number: string;
  pnr_status: string;
  passenger_details: any[];
  fare_details: Record<string, any>;
  created_at: string;
}

export const flightGdsService = {
  /**
   * Search real-time flight offers via Amadeus GDS and PostgreSQL database.
   */
  async searchFlights(params: {
    origin: string;
    destination: string;
    departure_date: string;
    return_date?: string;
    adults?: number;
    children?: number;
    infants?: number;
    travel_class?: string;
    direct_flights_only?: boolean;
  }): Promise<FlightGdsOffer[]> {
    const res = await apiClient.post<{ success: boolean; data: FlightGdsOffer[] }>(
      "/flights/gds/search",
      {
        origin: params.origin.toUpperCase(),
        destination: params.destination.toUpperCase(),
        departure_date: params.departure_date,
        return_date: params.return_date || null,
        adults: params.adults || 1,
        children: params.children || 0,
        infants: params.infants || 0,
        travel_class: params.travel_class || "ECONOMY",
        direct_flights_only: params.direct_flights_only ?? false,
      }
    );
    return res.data || [];
  },

  /**
   * Submits booking directly to GDS, generating authentic 6-character PNR
   * and 13-digit e-ticket document number.
   */
  async bookFlightAndIssuePnr(payload: FlightGdsBookRequest): Promise<FlightGdsBookingResponse> {
    const res = await apiClient.post<{ success: boolean; data: FlightGdsBookingResponse }>(
      "/flights/gds/book",
      payload
    );
    return res.data;
  },

  /**
   * Look up live itinerary, ticket numbers, and manifest by PNR code.
   */
  async getPnrDetails(pnrCode: string): Promise<FlightGdsBookingResponse> {
    const res = await apiClient.get<{ success: boolean; data: FlightGdsBookingResponse }>(
      `/flights/gds/pnr/${pnrCode.toUpperCase().trim()}`
    );
    return res.data;
  },

  /**
   * Cancel PNR with GDS voiding / refund rules.
   */
  async cancelPnr(pnrCode: string, reason?: string): Promise<{ success: boolean; message: string }> {
    return apiClient.post(`/flights/gds/pnr/${pnrCode.toUpperCase().trim()}/cancel`, {
      reason: reason || "User requested cancellation",
    });
  },
};
