/**
 * Transit Telemetry & Railway Synchronization Service.
 * Connects React Native app to Bangladesh Railway live timetables,
 * Intercity Bus & Launch tracking, and Real-Time WebSocket GPS streams.
 */

import { Platform } from "react-native";
import { apiClient } from "./apiClient";

export interface RailwayStop {
  station_code: string;
  station_name_en: string;
  station_name_bn: string;
  arrival_time: string;
  departure_time: string;
  halt_minutes: number;
  distance_km: number;
  platform?: string;
}

export interface RailwayTrainSchedule {
  id: string;
  train_number: string;
  train_name: string;
  train_name_bn: string;
  train_type: string;
  origin_city: string;
  destination_city: string;
  departure_time: string;
  arrival_time: string;
  duration_text: string;
  off_day: string;
  total_distance_km: number;
  base_price: number;
  currency: string;
  available_seats: number;
  classes: string[];
  delay_minutes: number;
  running_status: string;
  confidence_score: number;
  is_live_telemetry: boolean;
  schedule_stops: RailwayStop[];
  last_synced_at?: string;
}

export interface TrainLiveStatus {
  train_number: string;
  train_name: string;
  train_name_bn: string;
  origin_city: string;
  destination_city: string;
  current_station: string;
  current_station_bn: string;
  next_station: string;
  next_station_bn: string;
  delay_minutes: number;
  speed_kmh: number;
  running_status: string;
  latitude: number;
  longitude: number;
  confidence_score: number;
  server_time: string;
}

export interface IntercityTransitItem {
  id: string;
  service_type: "bus" | "launch";
  operator_name: string;
  operator_name_bn: string;
  vehicle_number: string;
  route_code: string;
  origin_city: string;
  origin_bn: string;
  destination_city: string;
  destination_bn: string;
  terminal_point: string;
  departure_time: string;
  arrival_time: string;
  fare_bdt: number;
  vehicle_class: string;
  current_lat?: number;
  current_lng?: number;
  current_speed_kmh?: number;
  heading?: number;
  traffic_status?: string;
  status: string;
  updated_at: string;
}

export interface TelemetryGpsUpdate {
  type: string;
  trip_id?: string;
  delivery_job_id?: string;
  transit_id?: string;
  latitude: number;
  longitude: number;
  speed_kmh?: number;
  heading?: number;
  accuracy_meters?: number;
  eta_minutes?: number;
  status?: string;
  server_time: string;
}

const resolveWsBaseUrl = (): string => {
  const configured = process.env.EXPO_PUBLIC_API_URL || "http://localhost:8000/api/v1";
  const wsProtocol = configured.startsWith("https") ? "wss" : "ws";
  const bareHost = configured.replace(/^https?:\/\//, "").replace(/\/api\/v1\/?$/, "");
  
  if (Platform.OS === "android" && bareHost.includes("localhost")) {
    return `${wsProtocol}://10.0.2.2:8000/ws`;
  }
  return `${wsProtocol}://${bareHost}/ws`;
};

export const transitTelemetryService = {
  /**
   * Search Bangladesh Railway trains between cities.
   */
  async searchRailwaySchedules(
    origin: string,
    destination: string,
    travelDate?: string
  ): Promise<RailwayTrainSchedule[]> {
    const res = await apiClient.get<{ success: boolean; data: RailwayTrainSchedule[] }>(
      "/transit/railway/schedules",
      {
        params: {
          origin: origin.trim(),
          destination: destination.trim(),
          travel_date: travelDate,
        },
      }
    );
    return res.data || [];
  },

  /**
   * Get real-time running coordinates, speed, and delay for a train.
   */
  async getTrainLiveStatus(trainNumber: string): Promise<TrainLiveStatus> {
    const res = await apiClient.get<{ success: boolean; data: TrainLiveStatus }>(
      `/transit/railway/trains/${trainNumber.trim()}/live-status`
    );
    return res.data;
  },

  /**
   * Trigger master synchronization of Bangladesh Railway database.
   */
  async syncRailwayMasterData(): Promise<any> {
    return apiClient.post("/transit/railway/sync");
  },

  /**
   * Search intercity luxury buses and river launch telemetry.
   */
  async searchIntercityTransits(params?: {
    service_type?: "bus" | "launch";
    origin?: string;
    destination?: string;
  }): Promise<IntercityTransitItem[]> {
    const res = await apiClient.get<{ success: boolean; data: IntercityTransitItem[] }>(
      "/transit/intercity/search",
      { params }
    );
    return res.data || [];
  },

  /**
   * Connect to real-time WebSocket GPS telemetry stream.
   * Supports:
   *  - Rider Live Tracking: "rider"
   *  - Courier Delivery Live Tracking: "delivery"
   *  - Transit Bus/Launch/Train Live Tracking: "transit"
   */
  connectLiveTracking(
    type: "rider" | "delivery" | "transit",
    id: string,
    onLocationUpdate: (update: TelemetryGpsUpdate) => void,
    onStatusChange?: (status: "connected" | "disconnected" | "reconnecting") => void
  ): { disconnect: () => void; sendPing: (lat: number, lng: number, speed?: number) => void } {
    const wsBase = resolveWsBaseUrl();
    const url = `${wsBase}/tracking/${type}/${encodeURIComponent(id)}`;
    let ws: WebSocket | null = null;
    let heartbeatTimer: any = null;
    let isExplicitlyClosed = false;

    const connect = () => {
      try {
        ws = new WebSocket(url);

        ws.onopen = () => {
          onStatusChange?.("connected");
          // Heartbeat keep-alive every 20s
          heartbeatTimer = setInterval(() => {
            if (ws?.readyState === WebSocket.OPEN) {
              ws.send("ping");
            }
          }, 20000);
        };

        ws.onmessage = (event) => {
          if (event.data === "pong") return;
          try {
            const data = JSON.parse(event.data);
            if (data.type === "location_update" || data.type === "telemetry" || data.type === "connection_established") {
              onLocationUpdate(data);
            }
          } catch {
            // Non-JSON message ignored
          }
        };

        ws.onclose = () => {
          if (heartbeatTimer) clearInterval(heartbeatTimer);
          onStatusChange?.("disconnected");
          if (!isExplicitlyClosed) {
            onStatusChange?.("reconnecting");
            setTimeout(connect, 3000); // Auto reconnect backoff
          }
        };

        ws.onerror = () => {
          ws?.close();
        };
      } catch (err) {
        console.warn("WebSocket connection failure:", err);
      }
    };

    connect();

    return {
      disconnect: () => {
        isExplicitlyClosed = true;
        if (heartbeatTimer) clearInterval(heartbeatTimer);
        ws?.close();
      },
      sendPing: (lat: number, lng: number, speed: number = 0) => {
        if (ws?.readyState === WebSocket.OPEN) {
          ws.send(
            JSON.stringify({
              type: "location_ping",
              latitude: lat,
              longitude: lng,
              speed_kmh: speed,
              recorded_at: new Date().toISOString(),
            })
          );
        }
      },
    };
  },
};
