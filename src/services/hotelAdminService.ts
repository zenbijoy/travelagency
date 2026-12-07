import { apiClient } from "./apiClient";

type StandardResponse<T> = {
  success: boolean;
  message?: string;
  data?: T;
};

async function unwrap<T>(request: Promise<StandardResponse<T>>): Promise<T> {
  const response = await request;
  if (!response.success || response.data === undefined) {
    throw new Error(response.message || "Hotel management request returned no data");
  }
  return response.data;
}

export const hotelAdminService = {
  listHotels: () =>
    unwrap<any[]>(apiClient.get("/admin/hotels", { params: { status: "all" } })),

  getHotel: (hotelId: string) =>
    unwrap<any>(apiClient.get(`/admin/hotels/${hotelId}`)),

  createHotel: (payload: Record<string, unknown>) =>
    unwrap<any>(apiClient.post("/admin/hotels", payload)),

  updateHotel: (hotelId: string, payload: Record<string, unknown>) =>
    unwrap<any>(apiClient.patch(`/admin/hotels/${hotelId}`, payload)),

  archiveHotel: (hotelId: string) =>
    unwrap<any>(apiClient.delete(`/admin/hotels/${hotelId}`)),

  listRooms: (hotelId: string, fromDate?: string, toDate?: string) =>
    unwrap<any[]>(apiClient.get(`/admin/hotels/${hotelId}/rooms`, {
      params: { from_date: fromDate, to_date: toDate },
    })),

  createRoom: (hotelId: string, payload: Record<string, unknown>) =>
    unwrap<any>(apiClient.post(`/admin/hotels/${hotelId}/rooms`, payload)),

  updateRoom: (hotelId: string, roomId: string, payload: Record<string, unknown>) =>
    unwrap<any>(apiClient.patch(`/admin/hotels/${hotelId}/rooms/${roomId}`, payload)),

  updateInventory: (hotelId: string, roomId: string, dates: Array<Record<string, unknown>>) =>
    unwrap<any>(apiClient.patch(`/admin/hotels/${hotelId}/rooms/${roomId}/inventory`, { dates })),

  getPricing: (hotelId: string) =>
    unwrap<any[]>(apiClient.get(`/admin/hotels/${hotelId}/pricing`)),

  updatePricing: (hotelId: string, rules: Array<Record<string, unknown>>) =>
    unwrap<any[]>(apiClient.put(`/admin/hotels/${hotelId}/pricing`, { rules })),

  getPolicies: (hotelId: string) =>
    unwrap<{ check_in_time: string; check_out_time: string; policies: Record<string, any> }>(
      apiClient.get(`/admin/hotels/${hotelId}/policies`)
    ),

  updatePolicies: (hotelId: string, policies: Record<string, any>) =>
    unwrap<any>(apiClient.put(`/admin/hotels/${hotelId}/policies`, { policies })),

  listReservations: (hotelId: string, fromDate?: string, toDate?: string) =>
    unwrap<any[]>(apiClient.get(`/admin/hotels/${hotelId}/reservations`, {
      params: { from_date: fromDate, to_date: toDate },
    })),

  reservationAction: (hotelId: string, bookingId: string, action: "check_in" | "check_out" | "no_show") =>
    unwrap<any>(apiClient.post(`/admin/hotels/${hotelId}/reservations/${bookingId}/actions`, { action })),

  downloadVoucher: (hotelId: string, bookingId: string) =>
    apiClient.download(`/admin/hotels/${hotelId}/reservations/${bookingId}/voucher`),
};
