"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { createSupabaseBrowserClient } from "@/lib/supabase-browser";
import { customApiClient } from "@/lib/api";
import type { BookingResponse, PaginatedResponse } from "@shopnojatra/api-client";

export default function BookingHistoryPage() {
  const router = useRouter();
  const [bookings, setBookings] = useState<BookingResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reminderNotice, setReminderNotice] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const supabase = createSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        if (!data.session) {
          router.replace("/auth/login?next=/account/bookings");
          return;
        }
        const response = await customApiClient.bookings.list({ page: 1, page_size: 20 });
        setBookings((response as PaginatedResponse<BookingResponse>).items);
      } catch (loadError) {
        setError(
          loadError instanceof Error
            ? loadError.message
            : "Booking history is temporarily unavailable.",
        );
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [router]);

  return (
    <section className="mx-auto max-w-5xl px-4 py-12">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-3xl font-bold text-navy-900">My bookings</h1>
        <Link
          href="/account/notifications"
          className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          Manage Timed Reminders
        </Link>
      </div>
      {loading && <p className="mt-6 text-slate-500">Loading bookings...</p>}
      {reminderNotice && (
        <p role="status" className="mt-4 rounded-xl bg-teal-50 p-3 text-sm font-medium text-teal-800">
          {reminderNotice}
        </p>
      )}
      {error && (
        <div role="alert" className="mt-6 rounded-xl bg-red-50 p-4 text-red-700">
          <p>{error}</p>
          <button type="button" onClick={() => window.location.reload()} className="mt-3 font-semibold underline">
            Retry
          </button>
        </div>
      )}
      {!loading && !error && bookings.length === 0 && (
        <p className="mt-6 rounded-xl border border-slate-200 bg-white p-6 text-slate-600">
          No bookings found for this account.
        </p>
      )}
      <div className="mt-6 space-y-4">
        {bookings.map((booking) => (
          <article key={booking.id} className="rounded-2xl border border-slate-200 bg-white p-5">
            <div className="flex flex-wrap justify-between gap-3">
              <div>
                <p className="text-xs uppercase tracking-wider text-slate-400">Reference</p>
                <p className="font-mono font-bold">{booking.booking_reference}</p>
              </div>
              <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold">
                {booking.status}
              </span>
            </div>
            <p className="mt-3 text-sm text-slate-600">
              {booking.destination_city} · {booking.number_of_guests} guest(s)
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={async () => {
                  try {
                    const res = await customApiClient.notifications.createFromBooking(booking.id, {
                      offsets_minutes: [1440, 120],
                      channels: ["in_app", "push"],
                    });
                    setReminderNotice(res.message);
                  } catch (remErr) {
                    setError(
                      remErr instanceof Error
                        ? remErr.message
                        : "Unable to create booking reminders.",
                    );
                  }
                }}
                className="rounded-lg border border-teal-200 bg-teal-50 px-3 py-1.5 text-xs font-semibold text-teal-800 hover:bg-teal-100"
              >
                Enable Auto Countdown Alerts (24h &amp; 2h)
              </button>
              <Link
                href={`/account/notifications?tab=scheduled&booking_id=${booking.id}`}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Set Custom Timed Alert
              </Link>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
