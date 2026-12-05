"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Bell, CheckCheck, Clock, Settings, Sparkles } from "lucide-react";
import type {
  NotificationInboxItemApi,
  NotificationSummaryApi,
} from "@shopnojatra/api-client";
import { customApiClient } from "../lib/api";

function getWsUrl(token: string): string {
  const apiBase =
    (typeof window !== "undefined" &&
    window.location.hostname !== "localhost" &&
    window.location.hostname !== "127.0.0.1"
      ? window.location.origin
      : undefined) ||
    process.env.NEXT_PUBLIC_API_URL?.replace(/\/api\/v1\/?$/, "") ||
    "http://localhost:8000";
  const wsBase = apiBase.replace(/^http/i, "ws");
  return `${wsBase}/ws/notifications?token=${encodeURIComponent(token)}`;
}

export function NotificationBell() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotificationInboxItemApi[]>([]);
  const [summary, setSummary] = useState<NotificationSummaryApi | null>(null);
  const [loading, setLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  const loadNotifications = useCallback(async () => {
    try {
      setLoading(true);
      const [sumRes, listRes] = await Promise.all([
        customApiClient.notifications.summary(),
        customApiClient.notifications.list({ page: 1, page_size: 6 }),
      ]);
      setSummary(sumRes);
      setItems(listRes.items || []);
    } catch {
      // Backend might be offline in local UI-only runs; degrade silently
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    let ws: WebSocket | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;

    async function init() {
      try {
        const { createSupabaseBrowserClient } = await import(
          "../lib/supabase-browser"
        );
        const supabase = createSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        const token = data.session?.access_token;
        if (!active) return;

        if (!token) {
          setIsAuthenticated(false);
          return;
        }
        setIsAuthenticated(true);
        await loadNotifications();

        if (typeof WebSocket !== "undefined") {
          ws = new WebSocket(getWsUrl(token));
          ws.onopen = () => {
            pingTimer = setInterval(() => {
              if (ws && ws.readyState === WebSocket.OPEN) {
                ws.send("ping");
              }
            }, 25000);
          };
          ws.onmessage = (evt) => {
            if (evt.data === "pong") return;
            try {
              const payload = JSON.parse(String(evt.data));
              if (payload?.type === "notification.created") {
                loadNotifications();
              }
            } catch {
              // ignore non-json frames
            }
          };
        }
      } catch {
        // Supabase env vars may be absent in guest/E2E preview
        if (active) setIsAuthenticated(false);
      }
    }

    init();

    return () => {
      active = false;
      if (pingTimer) clearInterval(pingTimer);
      if (ws) ws.close();
    };
  }, [loadNotifications]);

  useEffect(() => {
    function handleOutsideClick(e: MouseEvent) {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setOpen(false);
      }
    }
    if (open) {
      document.addEventListener("mousedown", handleOutsideClick);
    }
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [open]);

  const unreadCount = summary?.unread_count ?? items.filter((i) => !i.is_read).length;

  const handleMarkAllRead = async () => {
    try {
      await customApiClient.notifications.markAllRead();
      setItems((prev) => prev.map((i) => ({ ...i, is_read: true })));
      setSummary((prev) => (prev ? { ...prev, unread_count: 0 } : prev));
    } catch {
      // ignore
    }
  };

  const handleMarkRead = async (id: string) => {
    try {
      await customApiClient.notifications.markRead(id);
      setItems((prev) =>
        prev.map((i) => (i.id === id ? { ...i, is_read: true } : i)),
      );
      setSummary((prev) =>
        prev
          ? { ...prev, unread_count: Math.max(0, prev.unread_count - 1) }
          : prev,
      );
    } catch {
      // ignore
    }
  };

  const handleSnoozeOneHour = async (id: string) => {
    try {
      await customApiClient.notifications.snooze(id, { snooze_minutes: 60 });
      setItems((prev) => prev.filter((i) => i.id !== id));
      setSummary((prev) =>
        prev
          ? {
              ...prev,
              unread_count: Math.max(0, prev.unread_count - 1),
              snoozed_count: prev.snoozed_count + 1,
            }
          : prev,
      );
    } catch {
      // ignore
    }
  };

  if (!isAuthenticated) {
    return (
      <Link
        href="/account/notifications"
        aria-label="Notifications"
        title="Notifications & Timed Reminders"
        className="relative rounded-lg border border-slate-200 p-2 text-slate-600 transition hover:bg-slate-100 hover:text-navy-900 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
      >
        <Bell className="h-4 w-4" />
      </Link>
    );
  }

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next) loadNotifications();
        }}
        aria-label="Notifications"
        aria-expanded={open}
        className="relative rounded-lg border border-slate-200 p-2 text-slate-600 transition hover:bg-slate-100 hover:text-navy-900 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
      >
        <Bell className="h-4 w-4" />
        {unreadCount > 0 && (
          <span className="absolute -right-1.5 -top-1.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-50 mt-2 w-96 max-w-[92vw] overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3 dark:border-slate-800">
            <div>
              <p className="text-sm font-bold text-slate-900 dark:text-white">
                Notifications
              </p>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                {unreadCount} unread · {summary?.active_scheduled_count ?? 0}{" "}
                timed reminder(s)
              </p>
            </div>
            <div className="flex items-center gap-2">
              {unreadCount > 0 && (
                <button
                  type="button"
                  onClick={handleMarkAllRead}
                  className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-teal-700 hover:bg-teal-50 dark:text-teal-400 dark:hover:bg-slate-800"
                >
                  <CheckCheck className="h-3.5 w-3.5" />
                  Mark all
                </button>
              )}
              <Link
                href="/account/notifications?tab=preferences"
                onClick={() => setOpen(false)}
                aria-label="Notification preferences"
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
              >
                <Settings className="h-4 w-4" />
              </Link>
            </div>
          </div>

          <div className="max-h-80 divide-y divide-slate-100 overflow-y-auto dark:divide-slate-800">
            {loading && items.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500">
                Loading notifications...
              </div>
            ) : items.length === 0 ? (
              <div className="p-6 text-center">
                <Sparkles className="mx-auto mb-2 h-6 w-6 text-slate-400" />
                <p className="text-xs font-medium text-slate-600 dark:text-slate-300">
                  You&apos;re all caught up!
                </p>
              </div>
            ) : (
              items.map((item) => (
                <div
                  key={item.id}
                  className={`px-4 py-3 transition hover:bg-slate-50 dark:hover:bg-slate-800/60 ${
                    !item.is_read ? "bg-sky-50/50 dark:bg-sky-950/20" : ""
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => handleMarkRead(item.id)}
                      className="flex-1 text-left"
                    >
                      <div className="flex items-center gap-1.5">
                        {!item.is_read && (
                          <span className="h-2 w-2 rounded-full bg-teal-600" />
                        )}
                        <span className="text-[10px] font-bold uppercase tracking-wide text-slate-500">
                          {item.category.replace(/_/g, " ")}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs font-bold text-slate-900 dark:text-white">
                        {item.title}
                      </p>
                      <p className="mt-0.5 line-clamp-2 text-xs text-slate-600 dark:text-slate-300">
                        {item.message}
                      </p>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleSnoozeOneHour(item.id)}
                      title="Snooze for 1 hour"
                      className="rounded p-1 text-slate-400 hover:bg-slate-200/70 hover:text-slate-700 dark:hover:bg-slate-700"
                    >
                      <Clock className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="flex items-center justify-between border-t border-slate-100 bg-slate-50 px-4 py-2.5 dark:border-slate-800 dark:bg-slate-950/60">
            <Link
              href="/account/notifications"
              onClick={() => setOpen(false)}
              className="text-xs font-bold text-navy-900 hover:underline dark:text-gold-400"
            >
              Open Notification Center
            </Link>
            <Link
              href="/account/notifications?tab=scheduled"
              onClick={() => setOpen(false)}
              className="text-xs font-semibold text-teal-700 hover:underline dark:text-teal-400"
            >
              + Set Timed Alert
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
