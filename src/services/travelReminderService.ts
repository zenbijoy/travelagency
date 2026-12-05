import AsyncStorage from "@react-native-async-storage/async-storage";
import { Platform } from "react-native";
import * as Notifications from "expo-notifications";
import {
  personalizationService,
  type ScheduledNotificationCreatePayload,
  type ScheduledNotificationItem,
} from "./personalizationService";

export interface JourneyReminderConfig {
  bookingReference: string;
  bookingId?: string;
  title: string;
  origin?: string;
  destination: string;
  departureTime?: string;
  travelDate: string | Date;
  serviceType: "flight" | "train" | "bus" | "launch" | "hotel" | "tour";
}

export interface StoredReminder {
  id: string;
  bookingReference: string;
  title: string;
  departureIso: string;
  remind24hIso: string;
  remind2hIso: string;
  localNotificationIds?: string[];
  backendReminderIds?: string[];
  status: "scheduled" | "completed" | "cancelled";
  createdAt: string;
}

const STORAGE_KEY = "@shopno_journey_reminders_list";

async function scheduleLocalDeviceNotification(params: {
  title: string;
  body: string;
  triggerDate: Date;
  data?: Record<string, any>;
}): Promise<string | null> {
  if (Platform.OS === "web") return null;
  if (params.triggerDate.getTime() <= Date.now() + 5000) return null;
  try {
    const perms = await Notifications.getPermissionsAsync();
    if (perms.status !== "granted") {
      return null;
    }
    const id = await Notifications.scheduleNotificationAsync({
      content: {
        title: params.title,
        body: params.body,
        data: params.data || {},
        sound: true,
      },
      trigger: {
        type: Notifications.SchedulableTriggerInputTypes.DATE,
        date: params.triggerDate,
      },
    });
    return id;
  } catch {
    return null;
  }
}

export const travelReminderService = {
  /**
   * Schedule automated 24-hour and 2-hour reminders before journey across
   * local device notifications, backend ScheduledNotification API, and AsyncStorage cache.
   */
  async scheduleJourneyReminders(
    config: JourneyReminderConfig
  ): Promise<{ success: boolean; remind24h: Date; remind2h: Date; message: string }> {
    try {
      let departureDate: Date;
      if (config.travelDate instanceof Date) {
        departureDate = new Date(config.travelDate.getTime());
      } else {
        departureDate = new Date(config.travelDate);
      }

      if (config.departureTime && config.departureTime.includes(":")) {
        const parts = config.departureTime.trim().split(" ");
        const [hoursStr, minutesStr] = parts[0].split(":");
        let h = parseInt(hoursStr, 10);
        const m = parseInt(minutesStr, 10) || 0;
        if (parts[1] && parts[1].toUpperCase() === "PM" && h < 12) h += 12;
        if (parts[1] && parts[1].toUpperCase() === "AM" && h === 12) h = 0;
        departureDate.setHours(h, m, 0, 0);
      } else {
        departureDate.setHours(8, 0, 0, 0);
      }

      const remind24h = new Date(departureDate.getTime() - 24 * 60 * 60 * 1000);
      const remind2h = new Date(departureDate.getTime() - 2 * 60 * 60 * 1000);

      // 1. Schedule real local OS notifications when on native mobile
      const localIds: string[] = [];
      const id24 = await scheduleLocalDeviceNotification({
        title: `২৪ ঘণ্টা বাকি: ${config.title}`,
        body: `${config.destination} যাত্রার জন্য টিকিট ও প্রয়োজনীয় ডকুমেন্ট প্রস্তুত রাখুন (${config.bookingReference})।`,
        triggerDate: remind24h,
        data: {
          type: "booking",
          bookingReference: config.bookingReference,
          route: "/(tabs)/trips",
        },
      });
      if (id24) localIds.push(id24);

      const id2 = await scheduleLocalDeviceNotification({
        title: `২ ঘণ্টা পর যাত্রা: ${config.title}`,
        body: `${config.destination} এর উদ্দেশ্যে রওনা হওয়ার সময় হয়েছে (${config.bookingReference})।`,
        triggerDate: remind2h,
        data: {
          type: "booking",
          bookingReference: config.bookingReference,
          route: "/(tabs)/trips",
        },
      });
      if (id2) localIds.push(id2);

      // 2. Sync with backend timed notification service if bookingId is present or custom schedule
      const backendIds: string[] = [];
      if (config.bookingId) {
        try {
          const res = await personalizationService.createBookingReminders(config.bookingId, {
            offsets_minutes: [1440, 120],
            channels: ["in_app", "push"],
          });
          res.items.forEach((it) => backendIds.push(it.id));
        } catch {
          // Offline / unauthenticated fallback keeps local reminder active
        }
      }

      const reminderRecord: StoredReminder = {
        id: `rem-${config.bookingReference}-${Date.now()}`,
        bookingReference: config.bookingReference,
        title: config.title,
        departureIso: departureDate.toISOString(),
        remind24hIso: remind24h.toISOString(),
        remind2hIso: remind2h.toISOString(),
        localNotificationIds: localIds,
        backendReminderIds: backendIds,
        status: "scheduled",
        createdAt: new Date().toISOString(),
      };

      const existingRaw = await AsyncStorage.getItem(STORAGE_KEY);
      const existingList: StoredReminder[] = existingRaw ? JSON.parse(existingRaw) : [];
      const updated = [
        reminderRecord,
        ...existingList.filter((r) => r.bookingReference !== config.bookingReference),
      ];

      await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(updated));

      return {
        success: true,
        remind24h,
        remind2h,
        message: "যাত্রার ২৪ ঘণ্টা এবং ২ ঘণ্টা পূর্বে স্বয়ংক্রিয় রিমাইন্ডার সেট করা হয়েছে।",
      };
    } catch (e: any) {
      console.warn("Failed to schedule journey reminders:", e);
      return {
        success: false,
        remind24h: new Date(),
        remind2h: new Date(),
        message: e?.message || "রিমাইন্ডার সেট করা যায়নি।",
      };
    }
  },

  /**
   * Schedule a custom timed or recurring notification via backend + local device fallback.
   */
  async scheduleCustomTimedNotification(
    payload: ScheduledNotificationCreatePayload
  ): Promise<{ backendItem: ScheduledNotificationItem | null; localId: string | null }> {
    let backendItem: ScheduledNotificationItem | null = null;
    try {
      backendItem = await personalizationService.createScheduledNotification(payload);
    } catch {
      // Fall back to local notification if offline
    }

    const triggerDate = new Date(payload.scheduled_for);
    const localId = await scheduleLocalDeviceNotification({
      title: payload.title,
      body: payload.message,
      triggerDate,
      data: {
        type: payload.category || "booking",
        route: payload.deep_link || "/(tabs)/trips",
      },
    });

    return { backendItem, localId };
  },

  /**
   * Check if a booking already has active automated reminders
   */
  async hasActiveReminder(bookingReference: string): Promise<boolean> {
    try {
      const raw = await AsyncStorage.getItem(STORAGE_KEY);
      if (!raw) return false;
      const list: StoredReminder[] = JSON.parse(raw);
      const found = list.find((r) => r.bookingReference === bookingReference);
      return !!found && found.status === "scheduled";
    } catch {
      return false;
    }
  },

  /**
   * Cancel reminder for a booking (including local OS scheduled notifications)
   */
  async cancelReminder(bookingReference: string): Promise<void> {
    try {
      const raw = await AsyncStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const list: StoredReminder[] = JSON.parse(raw);
      const target = list.find((r) => r.bookingReference === bookingReference);
      if (target?.localNotificationIds?.length && Platform.OS !== "web") {
        for (const nid of target.localNotificationIds) {
          await Notifications.cancelScheduledNotificationAsync(nid).catch(() => {});
        }
      }
      if (target?.backendReminderIds?.length) {
        for (const bid of target.backendReminderIds) {
          await personalizationService.deleteScheduledNotification(bid).catch(() => {});
        }
      }
      const updated = list.filter((r) => r.bookingReference !== bookingReference);
      await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
    } catch {
      // ignore
    }
  },
};
