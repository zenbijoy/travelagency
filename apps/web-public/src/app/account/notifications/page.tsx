"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Archive,
  Bell,
  BellRing,
  CalendarClock,
  CheckCheck,
  Clock,
  HelpCircle,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Search,
  Send,
  SlidersHorizontal,
  Sparkles,
  Trash2,
} from "lucide-react";
import type {
  NotificationChannelType,
  NotificationInboxItemApi,
  NotificationSummaryApi,
  NotificationWhyApi,
  ScheduledNotificationApi,
  ScheduledReminderType,
  ScheduledScheduleType,
  UserNotificationPreferencesApi,
} from "@shopnojatra/api-client";
import { customApiClient } from "@/lib/api";
import { createSupabaseBrowserClient } from "@/lib/supabase-browser";

type ActiveTab = "inbox" | "scheduled" | "automation";

const CATEGORIES = [
  { key: "all", label: "All" },
  { key: "booking", label: "Bookings" },
  { key: "flight_alerts", label: "Flight Alerts" },
  { key: "price_alerts", label: "Price Alerts" },
  { key: "marketing", label: "Offers & Discovery" },
  { key: "security", label: "Security" },
  { key: "system", label: "System" },
];

const REMINDER_PRESETS: Array<{
  type: ScheduledReminderType;
  label: string;
  title: string;
  message: string;
}> = [
  {
    type: "flight_checkin",
    label: "Flight Check-In",
    title: "Online Flight Check-In Opens",
    message: "Check in online, confirm your seat, and keep your e-ticket ready.",
  },
  {
    type: "packing",
    label: "Packing Checklist",
    title: "Pack Travel Essentials",
    message: "Pack NID/Passport, chargers, medicines, and weather-appropriate outfits.",
  },
  {
    type: "hotel_checkin",
    label: "Hotel Check-In",
    title: "Hotel Arrival & Check-In Reminder",
    message: "Keep your hotel reservation voucher and photo ID ready for check-in.",
  },
  {
    type: "document_expiry",
    label: "Passport / Visa Check",
    title: "Verify Travel Documents",
    message: "Double-check passport validity, visa papers, and emergency contacts.",
  },
];

function toLocalDatetimeInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function NotificationsCenterContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialTabParam = searchParams.get("tab");
  const initialBookingId = searchParams.get("booking_id") || "";

  const [activeTab, setActiveTab] = useState<ActiveTab>(
    initialTabParam === "scheduled"
      ? "scheduled"
      : initialTabParam === "preferences" || initialTabParam === "automation"
      ? "automation"
      : "inbox",
  );

  const [loading, setLoading] = useState(true);
  const [bannerMessage, setBannerMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Inbox state
  const [inboxItems, setInboxItems] = useState<NotificationInboxItemApi[]>([]);
  const [summary, setSummary] = useState<NotificationSummaryApi | null>(null);
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [archivedOnly, setArchivedOnly] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [whyDetails, setWhyDetails] = useState<NotificationWhyApi | null>(null);

  // Scheduled / Timed notification state
  const [scheduledItems, setScheduledItems] = useState<ScheduledNotificationApi[]>([]);
  const [remTitle, setRemTitle] = useState("");
  const [remMessage, setRemMessage] = useState("");
  const [remType, setRemType] = useState<ScheduledReminderType>("custom");
  const [remScheduleType, setRemScheduleType] = useState<ScheduledScheduleType>("once");
  const [remDateTime, setRemDateTime] = useState(() =>
    toLocalDatetimeInputValue(new Date(Date.now() + 2 * 60 * 60 * 1000)),
  );
  const [remIntervalMinutes, setRemIntervalMinutes] = useState("180");
  const [remChannels, setRemChannels] = useState<NotificationChannelType[]>([
    "in_app",
    "push",
  ]);
  const [remBypassQuiet, setRemBypassQuiet] = useState(false);
  const [remBookingId, setRemBookingId] = useState(initialBookingId);
  const [creatingReminder, setCreatingReminder] = useState(false);

  // Automatic & Preferences state
  const [prefs, setPrefs] = useState<UserNotificationPreferencesApi | null>(null);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [syncingAuto, setSyncingAuto] = useState(false);
  const [sendingTest, setSendingTest] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      setError(null);
      const supabase = createSupabaseBrowserClient();
      const { data } = await supabase.auth.getSession();
      if (!data.session) {
        router.replace("/auth/login?next=/account/notifications");
        return;
      }

      const [sumRes, inboxRes, schedRes, prefRes] = await Promise.all([
        customApiClient.notifications.summary(),
        customApiClient.notifications.list({
          page: 1,
          page_size: 40,
          category: categoryFilter !== "all" ? categoryFilter : undefined,
          unread_only: unreadOnly,
          archived_only: archivedOnly,
          include_archived: archivedOnly,
          q: searchQuery.trim() || undefined,
        }),
        customApiClient.notifications.listScheduled(),
        customApiClient.notifications.getPreferences(),
      ]);

      setSummary(sumRes);
      setInboxItems(inboxRes.items);
      setScheduledItems(schedRes.items);
      setPrefs(prefRes);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load notifications right now.",
      );
    } finally {
      setLoading(false);
    }
  }, [archivedOnly, categoryFilter, router, searchQuery, unreadOnly]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const showNotice = (msg: string) => {
    setBannerMessage(msg);
    setTimeout(() => setBannerMessage(null), 4000);
  };

  const handleMarkRead = async (id: string) => {
    await customApiClient.notifications.markRead(id);
    await loadAll();
  };

  const handleMarkAllRead = async () => {
    const res = await customApiClient.notifications.markAllRead();
    showNotice(`Marked ${res.marked_count} notification(s) as read.`);
    await loadAll();
  };

  const handleSnooze = async (id: string, minutes: number) => {
    await customApiClient.notifications.snooze(id, { snooze_minutes: minutes });
    showNotice(`Notification snoozed for ${minutes >= 60 ? `${minutes / 60}h` : `${minutes}m`}.`);
    await loadAll();
  };

  const handleArchiveToggle = async (item: NotificationInboxItemApi) => {
    if (item.archived_at) {
      await customApiClient.notifications.unarchive(item.id);
      showNotice("Restored notification to inbox.");
    } else {
      await customApiClient.notifications.archive(item.id);
      showNotice("Notification archived.");
    }
    await loadAll();
  };

  const handleDeleteInbox = async (id: string) => {
    await customApiClient.notifications.remove(id);
    showNotice("Notification deleted.");
    await loadAll();
  };

  const handleOpenWhy = async (id: string) => {
    const details = await customApiClient.notifications.why(id);
    setWhyDetails(details);
  };

  const handleCreateScheduled = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!remTitle.trim() || !remMessage.trim()) {
      setError("Please enter both a reminder title and message.");
      return;
    }
    try {
      setCreatingReminder(true);
      setError(null);
      const isoTime = new Date(remDateTime).toISOString();
      await customApiClient.notifications.createScheduled({
        title: remTitle.trim(),
        message: remMessage.trim(),
        reminder_type: remType,
        schedule_type: remScheduleType,
        scheduled_for: isoTime,
        timezone: prefs?.notification_preferences.timezone || "Asia/Dhaka",
        interval_minutes:
          remScheduleType === "custom_interval"
            ? Math.max(5, Number(remIntervalMinutes) || 60)
            : undefined,
        channels: remChannels.length > 0 ? remChannels : ["in_app"],
        bypass_quiet_hours: remBypassQuiet,
        booking_id: remBookingId.trim() || undefined,
      });
      setRemTitle("");
      setRemMessage("");
      showNotice("Timed notification scheduled successfully!");
      await loadAll();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to schedule timed notification.",
      );
    } finally {
      setCreatingReminder(false);
    }
  };

  const handleToggleReminderChannel = (ch: NotificationChannelType) => {
    setRemChannels((prev) =>
      prev.includes(ch) ? prev.filter((c) => c !== ch) : [...prev, ch],
    );
  };

  const handlePauseResume = async (item: ScheduledNotificationApi) => {
    if (item.status === "active") {
      await customApiClient.notifications.pauseScheduled(item.id);
      showNotice("Timed reminder paused.");
    } else if (item.status === "paused") {
      await customApiClient.notifications.resumeScheduled(item.id);
      showNotice("Timed reminder resumed.");
    }
    await loadAll();
  };

  const handleTriggerScheduledNow = async (id: string) => {
    await customApiClient.notifications.triggerScheduledNow(id);
    showNotice("Timed notification triggered and delivered to your inbox!");
    await loadAll();
  };

  const handleDeleteScheduled = async (id: string) => {
    await customApiClient.notifications.deleteScheduled(id);
    showNotice("Timed notification deleted.");
    await loadAll();
  };

  const handleUpdatePref = async (patch: Record<string, unknown>) => {
    try {
      setSavingPrefs(true);
      const updated = await customApiClient.notifications.updatePreferences(patch);
      setPrefs(updated);
      showNotice("Notification preferences saved.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to save preferences.",
      );
    } finally {
      setSavingPrefs(false);
    }
  };

  const handleSyncAutomaticReminders = async () => {
    try {
      setSyncingAuto(true);
      const res = await customApiClient.notifications.syncAutomaticReminders();
      showNotice(res.message);
      await loadAll();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to sync automatic reminders.",
      );
    } finally {
      setSyncingAuto(false);
    }
  };

  const handleSendTestNotification = async () => {
    try {
      setSendingTest(true);
      const res = await customApiClient.notifications.sendTest({
        channels: ["in_app", "push"],
        bypass_quiet_hours: true,
      });
      showNotice(
        `Test delivered via: ${
          res.dispatched_channels.join(", ") || "in_app"
        }`,
      );
      await loadAll();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to send test notification.",
      );
    } finally {
      setSendingTest(false);
    }
  };

  return (
    <section className="mx-auto max-w-6xl px-4 py-10">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-navy-900 dark:text-white">
            Notifications &amp; Timed Reminders
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Manage real-time alerts, set timed or recurring travel reminders,
            and configure automatic trip notifications.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleSendTestNotification}
            disabled={sendingTest}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            <Send className="h-3.5 w-3.5" />
            {sendingTest ? "Sending..." : "Send Test Alert"}
          </button>
          <button
            type="button"
            onClick={handleSyncAutomaticReminders}
            disabled={syncingAuto}
            className="inline-flex items-center gap-1.5 rounded-xl bg-teal-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${syncingAuto ? "animate-spin" : ""}`}
            />
            {syncingAuto ? "Syncing..." : "Sync Auto Trip Reminders"}
          </button>
        </div>
      </div>

      {/* Summary Strip */}
      {summary && (
        <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <p className="text-xs font-medium text-slate-500">Unread Inbox</p>
            <p className="mt-1 text-2xl font-bold text-navy-900 dark:text-white">
              {summary.unread_count}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <p className="text-xs font-medium text-slate-500">
              Active Timed Alerts
            </p>
            <p className="mt-1 text-2xl font-bold text-teal-700 dark:text-teal-400">
              {summary.active_scheduled_count}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <p className="text-xs font-medium text-slate-500">Snoozed</p>
            <p className="mt-1 text-2xl font-bold text-amber-600">
              {summary.snoozed_count}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <p className="text-xs font-medium text-slate-500">
              Auto Rules Active
            </p>
            <p className="mt-1 text-2xl font-bold text-indigo-600 dark:text-indigo-400">
              {summary.auto_notifications_enabled_count} / 6
            </p>
          </div>
        </div>
      )}

      {bannerMessage && (
        <div
          role="status"
          className="mt-4 rounded-xl border border-teal-200 bg-teal-50 px-4 py-3 text-sm font-medium text-teal-900 dark:border-teal-800 dark:bg-teal-950/40 dark:text-teal-200"
        >
          {bannerMessage}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/40 dark:text-red-300"
        >
          {error}
        </div>
      )}

      {/* Tabs */}
      <div className="mt-6 flex flex-wrap gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
        <button
          type="button"
          onClick={() => setActiveTab("inbox")}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
            activeTab === "inbox"
              ? "bg-navy-900 text-white dark:bg-gold-500 dark:text-navy-950"
              : "bg-white text-slate-700 hover:bg-slate-100 dark:bg-slate-900 dark:text-slate-300"
          }`}
        >
          <Bell className="h-4 w-4" />
          Inbox ({summary?.unread_count ?? 0})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("scheduled")}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
            activeTab === "scheduled"
              ? "bg-navy-900 text-white dark:bg-gold-500 dark:text-navy-950"
              : "bg-white text-slate-700 hover:bg-slate-100 dark:bg-slate-900 dark:text-slate-300"
          }`}
        >
          <CalendarClock className="h-4 w-4" />
          Set Timed Notifications ({scheduledItems.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("automation")}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
            activeTab === "automation"
              ? "bg-navy-900 text-white dark:bg-gold-500 dark:text-navy-950"
              : "bg-white text-slate-700 hover:bg-slate-100 dark:bg-slate-900 dark:text-slate-300"
          }`}
        >
          <SlidersHorizontal className="h-4 w-4" />
          Automatic &amp; Channel Settings
        </button>
      </div>

      {loading ? (
        <div className="mt-10 text-center text-sm text-slate-500">
          Loading your notification workspace...
        </div>
      ) : activeTab === "inbox" ? (
        <div className="mt-6 space-y-4">
          {/* Inbox Filters */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="relative min-w-[220px] flex-1">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search notifications..."
                className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setUnreadOnly((v) => !v)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                  unreadOnly
                    ? "bg-teal-700 text-white"
                    : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                }`}
              >
                Unread Only
              </button>
              <button
                type="button"
                onClick={() => setArchivedOnly((v) => !v)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                  archivedOnly
                    ? "bg-amber-600 text-white"
                    : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                }`}
              >
                {archivedOnly ? "Viewing Archived" : "Show Archived"}
              </button>
              <button
                type="button"
                onClick={handleMarkAllRead}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200"
              >
                <CheckCheck className="h-3.5 w-3.5" />
                Mark All Read
              </button>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {CATEGORIES.map((c) => (
              <button
                key={c.key}
                type="button"
                onClick={() => setCategoryFilter(c.key)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                  categoryFilter === c.key
                    ? "bg-navy-900 text-white dark:bg-gold-500 dark:text-navy-950"
                    : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>

          {inboxItems.length === 0 ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center dark:border-slate-800 dark:bg-slate-900">
              <Sparkles className="mx-auto h-8 w-8 text-slate-400" />
              <p className="mt-2 text-base font-bold text-slate-800 dark:text-white">
                No matching notifications
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Try switching filters or set a custom timed reminder.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {inboxItems.map((item) => (
                <article
                  key={item.id}
                  className={`rounded-2xl border bg-white p-5 transition dark:bg-slate-900 ${
                    !item.is_read
                      ? "border-l-4 border-slate-200 border-l-teal-600 dark:border-slate-700"
                      : "border-slate-200 dark:border-slate-800"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[10px] font-bold uppercase text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                          {item.category.replace(/_/g, " ")}
                        </span>
                        <span className="text-xs text-slate-400">
                          {new Date(item.created_at).toLocaleString()}
                        </span>
                      </div>
                      <h2 className="text-base font-bold text-slate-900 dark:text-white">
                        {item.title}
                      </h2>
                      <p className="text-sm text-slate-600 dark:text-slate-300">
                        {item.message}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {!item.is_read && (
                        <button
                          type="button"
                          onClick={() => handleMarkRead(item.id)}
                          className="rounded-lg bg-teal-50 px-2.5 py-1.5 text-xs font-semibold text-teal-700 hover:bg-teal-100 dark:bg-teal-950/40 dark:text-teal-300"
                        >
                          Mark read
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleSnooze(item.id, 60)}
                        className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200"
                      >
                        <Clock className="h-3.5 w-3.5" />
                        Snooze 1h
                      </button>
                      <button
                        type="button"
                        onClick={() => handleSnooze(item.id, 1440)}
                        className="rounded-lg bg-slate-100 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200"
                      >
                        Tomorrow
                      </button>
                      <button
                        type="button"
                        onClick={() => handleOpenWhy(item.id)}
                        title="Why am I seeing this?"
                        className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        <HelpCircle className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleArchiveToggle(item)}
                        title={item.archived_at ? "Unarchive" : "Archive"}
                        className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        <Archive className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteInbox(item.id)}
                        title="Delete"
                        className="rounded-lg p-1.5 text-red-500 hover:bg-red-50 dark:hover:bg-red-950/30"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      ) : activeTab === "scheduled" ? (
        <div className="mt-6 grid gap-6 lg:grid-cols-12">
          {/* Create Timed Notification Form */}
          <form
            onSubmit={handleCreateScheduled}
            className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 lg:col-span-5 dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex items-center gap-2">
              <Plus className="h-5 w-5 text-teal-700" />
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                Set Timed Notification
              </h2>
            </div>

            <div>
              <p className="mb-1.5 text-xs font-semibold text-slate-500">
                Quick Templates
              </p>
              <div className="flex flex-wrap gap-1.5">
                {REMINDER_PRESETS.map((p) => (
                  <button
                    key={p.type}
                    type="button"
                    onClick={() => {
                      setRemType(p.type);
                      setRemTitle(p.title);
                      setRemMessage(p.message);
                    }}
                    className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Title
              </label>
              <input
                type="text"
                required
                value={remTitle}
                onChange={(e) => setRemTitle(e.target.value)}
                placeholder="e.g., Check in for Cox's Bazar flight"
                className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Reminder Message
              </label>
              <textarea
                required
                rows={3}
                value={remMessage}
                onChange={(e) => setRemMessage(e.target.value)}
                placeholder="What should this timed alert remind you about?"
                className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Recurrence
                </label>
                <select
                  value={remScheduleType}
                  onChange={(e) =>
                    setRemScheduleType(e.target.value as ScheduledScheduleType)
                  }
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-white"
                >
                  <option value="once">One-Time</option>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                  <option value="custom_interval">Custom Interval</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Date &amp; Time
                </label>
                <input
                  type="datetime-local"
                  required
                  value={remDateTime}
                  onChange={(e) => setRemDateTime(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-white"
                />
              </div>
            </div>

            {remScheduleType === "custom_interval" && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Repeat Every (minutes)
                </label>
                <input
                  type="number"
                  min={5}
                  value={remIntervalMinutes}
                  onChange={(e) => setRemIntervalMinutes(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-white"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Delivery Channels
              </label>
              <div className="mt-1.5 flex flex-wrap gap-2">
                {(["in_app", "push", "email", "sms"] as NotificationChannelType[]).map(
                  (ch) => {
                    const active = remChannels.includes(ch);
                    return (
                      <button
                        key={ch}
                        type="button"
                        onClick={() => handleToggleReminderChannel(ch)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold uppercase ${
                          active
                            ? "bg-teal-700 text-white"
                            : "border border-slate-200 text-slate-600 dark:border-slate-700 dark:text-slate-300"
                        }`}
                      >
                        {ch.replace("_", " ")}
                      </button>
                    );
                  },
                )}
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={remBypassQuiet}
                onChange={(e) => setRemBypassQuiet(e.target.checked)}
                className="rounded border-slate-300"
              />
              Deliver at exact time even during Quiet Hours
            </label>

            {remBookingId && (
              <p className="text-xs text-slate-500">
                Linked Booking ID: <span className="font-mono">{remBookingId}</span>
              </p>
            )}

            <button
              type="submit"
              disabled={creatingReminder}
              className="w-full rounded-xl bg-navy-900 py-2.5 text-sm font-bold text-white hover:bg-navy-800 disabled:opacity-50 dark:bg-gold-500 dark:text-navy-950"
            >
              {creatingReminder ? "Scheduling..." : "Schedule Timed Notification"}
            </button>
          </form>

          {/* List of Timed Notifications */}
          <div className="space-y-3 lg:col-span-7">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              Your Scheduled &amp; Recurring Reminders
            </h2>
            {scheduledItems.length === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900">
                No timed notifications yet. Create one on the left or sync
                automatic reminders from your bookings.
              </div>
            ) : (
              scheduledItems.map((rem) => (
                <article
                  key={rem.id}
                  className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                            rem.status === "active"
                              ? "bg-teal-100 text-teal-800"
                              : rem.status === "paused"
                              ? "bg-amber-100 text-amber-800"
                              : "bg-slate-100 text-slate-600"
                          }`}
                        >
                          {rem.status}
                        </span>
                        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                          {rem.schedule_type.replace("_", " ")}
                        </span>
                        <span className="text-xs text-slate-400">
                          Sent {rem.trigger_count}x
                        </span>
                      </div>
                      <h3 className="mt-1.5 text-base font-bold text-slate-900 dark:text-white">
                        {rem.title}
                      </h3>
                      <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-300">
                        {rem.message}
                      </p>
                      <p className="mt-2 text-xs text-slate-500">
                        Next run:{" "}
                        <strong>
                          {rem.next_run_at
                            ? new Date(rem.next_run_at).toLocaleString()
                            : "Completed"}
                        </strong>{" "}
                        · Channels: {rem.channels.join(", ")}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {rem.status === "active" || rem.status === "paused" ? (
                        <button
                          type="button"
                          onClick={() => handlePauseResume(rem)}
                          className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200"
                        >
                          {rem.status === "active" ? (
                            <>
                              <Pause className="h-3.5 w-3.5" /> Pause
                            </>
                          ) : (
                            <>
                              <Play className="h-3.5 w-3.5" /> Resume
                            </>
                          )}
                        </button>
                      ) : null}
                      <button
                        type="button"
                        onClick={() => handleTriggerScheduledNow(rem.id)}
                        className="inline-flex items-center gap-1 rounded-lg bg-teal-50 px-2.5 py-1.5 text-xs font-semibold text-teal-700 hover:bg-teal-100 dark:bg-teal-950/40 dark:text-teal-300"
                      >
                        <BellRing className="h-3.5 w-3.5" />
                        Run Now
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteScheduled(rem.id)}
                        className="rounded-lg p-1.5 text-red-500 hover:bg-red-50 dark:hover:bg-red-950/30"
                        aria-label="Delete reminder"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </article>
              ))
            )}
          </div>
        </div>
      ) : (
        /* Automatic & Channel Preferences */
        prefs && (
          <div className="mt-6 grid gap-6 md:grid-cols-2">
            <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                Automatic Notification Rules
              </h2>
              <p className="text-xs text-slate-500">
                Choose which smart travel triggers run automatically for your
                account.
              </p>

              {(
                [
                  [
                    "auto_trip_reminders",
                    "Automatic Trip Countdown Reminders (7d / 3d / 1d / 2h)",
                  ],
                  [
                    "auto_checkin_reminders",
                    "Hotel Check-In & Check-Out Reminders",
                  ],
                  [
                    "auto_price_drop_alerts",
                    "Automatic Fare & Price Drop Alerts",
                  ],
                  [
                    "auto_weather_alerts",
                    "Verified Destination Weather Advisories",
                  ],
                  [
                    "auto_abandoned_search",
                    "Incomplete Booking & Saved Search Reminders",
                  ],
                  [
                    "auto_digest_enabled",
                    "Personalized Travel Digest Roundups",
                  ],
                ] as const
              ).map(([key, label]) => {
                const checked = Boolean(prefs.notification_preferences[key]);
                return (
                  <label
                    key={key}
                    className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-slate-100 p-3 dark:border-slate-800"
                  >
                    <span className="text-sm font-medium text-slate-800 dark:text-slate-200">
                      {label}
                    </span>
                    <input
                      type="checkbox"
                      disabled={savingPrefs}
                      checked={checked}
                      onChange={(e) =>
                        handleUpdatePref({ [key]: e.target.checked })
                      }
                      className="h-4 w-4 accent-teal-700"
                    />
                  </label>
                );
              })}
            </div>

            <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                Channels, Quiet Hours &amp; Digest
              </h2>

              <div className="grid grid-cols-2 gap-2">
                {(
                  [
                    ["in_app_enabled", "In-App Inbox"],
                    ["push_enabled", "Push Alerts"],
                    ["email_enabled", "Email"],
                    ["sms_enabled", "SMS"],
                  ] as const
                ).map(([key, label]) => (
                  <label
                    key={key}
                    className="flex cursor-pointer items-center justify-between rounded-xl border border-slate-100 p-3 dark:border-slate-800"
                  >
                    <span className="text-sm font-medium">{label}</span>
                    <input
                      type="checkbox"
                      disabled={savingPrefs}
                      checked={Boolean(prefs.notification_preferences[key])}
                      onChange={(e) =>
                        handleUpdatePref({ [key]: e.target.checked })
                      }
                      className="h-4 w-4 accent-teal-700"
                    />
                  </label>
                ))}
              </div>

              <div className="rounded-xl border border-slate-100 p-4 dark:border-slate-800">
                <label className="flex cursor-pointer items-center justify-between">
                  <span className="text-sm font-semibold">
                    Quiet Hours ({prefs.notification_preferences.quiet_hours_start}{" "}
                    - {prefs.notification_preferences.quiet_hours_end})
                  </span>
                  <input
                    type="checkbox"
                    disabled={savingPrefs}
                    checked={prefs.notification_preferences.quiet_hours_enabled}
                    onChange={(e) =>
                      handleUpdatePref({
                        quiet_hours_enabled: e.target.checked,
                      })
                    }
                    className="h-4 w-4 accent-teal-700"
                  />
                </label>
                <p className="mt-1 text-xs text-slate-500">
                  Critical booking confirmations, OTPs, and SOS alerts always
                  bypass quiet hours.
                </p>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">
                  Travel Digest Frequency
                </label>
                <div className="mt-2 flex gap-2">
                  {(["daily", "weekly", "disabled"] as const).map((freq) => (
                    <button
                      key={freq}
                      type="button"
                      disabled={savingPrefs}
                      onClick={() =>
                        handleUpdatePref({ digest_frequency: freq })
                      }
                      className={`rounded-xl px-4 py-2 text-xs font-bold capitalize ${
                        prefs.digest_frequency === freq
                          ? "bg-navy-900 text-white dark:bg-gold-500 dark:text-navy-950"
                          : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                      }`}
                    >
                      {freq}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )
      )}

      {/* Why Am I Seeing This Modal */}
      {whyDetails && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
        >
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl dark:bg-slate-900">
            <h3 className="text-lg font-bold text-slate-900 dark:text-white">
              Why am I seeing this?
            </h3>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
              {whyDetails.summary}
            </p>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-slate-600 dark:text-slate-400">
              {whyDetails.explanation_factors.map((f, idx) => (
                <li key={idx}>{f}</li>
              ))}
            </ul>
            <button
              type="button"
              onClick={() => setWhyDetails(null)}
              className="mt-5 w-full rounded-xl bg-navy-900 py-2 text-sm font-bold text-white dark:bg-gold-500 dark:text-navy-950"
            >
              Close
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

export default function NotificationsCenterPage() {
  return (
    <Suspense
      fallback={
        <section className="mx-auto max-w-6xl px-4 py-10 text-sm text-slate-500">
          Loading notifications...
        </section>
      }
    >
      <NotificationsCenterContent />
    </Suspense>
  );
}
