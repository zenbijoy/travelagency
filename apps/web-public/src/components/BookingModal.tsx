'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import type { BookingResponse, PublicQuoteResponse } from '@shopnojatra/api-client';
import { customApiClient, downloadBookingTicketPdf } from '../lib/api';
import { createSupabaseBrowserClient } from '../lib/supabase-browser';
import { XIcon } from './icons';

interface BookingModalProps {
  isOpen: boolean;
  onClose: () => void;
  productType: string;
  productId: string;
  productTitle: string;
  destinationCity: string;
  basePriceBDT: number;
  roomId?: string;
  roomName?: string;
}

type PaymentMethod = 'bkash' | 'nagad' | 'rocket' | 'card' | 'stripe';

export function BookingModal({
  isOpen,
  onClose,
  productType,
  productId,
  productTitle,
  destinationCity,
  basePriceBDT,
  roomId,
  roomName,
}: BookingModalProps) {
  const dialogRef = useRef<HTMLElement>(null);
  const [isSignedIn, setIsSignedIn] = useState<boolean | null>(null);
  const [quantity, setQuantity] = useState(1);
  const [startDate, setStartDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 1);
    return d.toISOString().slice(0, 10);
  });
  const [endDate, setEndDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 2);
    return d.toISOString().slice(0, 10);
  });
  const [quote, setQuote] = useState<PublicQuoteResponse | null>(null);
  const [quoteLoading, setQuoteLoading] = useState(false);
  const [quoteError, setQuoteError] = useState<string | null>(null);

  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>('bkash');
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [confirmedBooking, setConfirmedBooking] = useState<BookingResponse | null>(null);
  const [paymentInitiated, setPaymentInitiated] = useState<{
    transactionId?: string | null;
    redirectUrl?: string | null;
    method: string;
  } | null>(null);
  const [paying, setPaying] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const dialog = dialogRef.current;
    const closeButton = dialog?.querySelector<HTMLElement>('button');
    closeButton?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      previousFocus?.focus();
    };
  }, [isOpen, onClose]);

  useEffect(() => {
    if (!isOpen || !productId) return;
    let active = true;
    setQuoteLoading(true);
    setQuoteError(null);
    setConfirmedBooking(null);
    setPaymentInitiated(null);
    setSubmitError(null);

    async function fetchServerQuote() {
      try {
        const supabase = createSupabaseBrowserClient();
        const { data } = await supabase.auth.getSession();
        if (!active) return;

        if (!data.session?.access_token) {
          setIsSignedIn(false);
          setQuote(null);
          setQuoteLoading(false);
          return;
        }
        setIsSignedIn(true);
        if (data.session.user?.email && !email) {
          setEmail(data.session.user.email);
        }

        const normalizedType = (['hotel', 'flight', 'tour', 'package', 'train', 'car'].includes(productType)
          ? productType
          : 'hotel') as 'hotel' | 'flight' | 'tour' | 'package' | 'train' | 'car';

        const res = await customApiClient.bookings.createQuote({
          product_type: normalizedType,
          product_id: productId,
          room_id: roomId || undefined,
          quantity,
          start_date: normalizedType === 'hotel' ? startDate : undefined,
          end_date: normalizedType === 'hotel' ? endDate : undefined,
        });

        if (!active) return;
        if (res?.success && res.data) {
          setQuote(res.data);
        } else {
          setQuote(null);
          setQuoteError('Server quote is currently unavailable for this item.');
        }
      } catch (err) {
        if (!active) return;
        setQuote(null);
        setQuoteError(
          err instanceof Error ? err.message : 'Unable to reach booking quote service.'
        );
      } finally {
        if (active) setQuoteLoading(false);
      }
    }

    fetchServerQuote();
    return () => {
      active = false;
    };
  }, [isOpen, productType, productId, roomId, quantity, startDate, endDate]);

  if (!isOpen) return null;

  const handleConfirmBooking = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!quote) return;
    setSubmitError(null);
    setSubmitting(true);

    try {
      const idempotencyKey =
        typeof crypto !== 'undefined' && crypto.randomUUID
          ? crypto.randomUUID()
          : `bk-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

      const allowedTypes = ['flight', 'hotel', 'tour', 'activity', 'transfer', 'package'] as const;
      type AllowedProductType = (typeof allowedTypes)[number];
      const normalizedType: AllowedProductType = allowedTypes.includes(productType as AllowedProductType)
        ? (productType as AllowedProductType)
        : 'hotel';

      const res = await customApiClient.bookings.create({
        quote_id: quote.quote_id,
        product_type: normalizedType,
        destination_city: destinationCity,
        start_date: startDate,
        end_date: normalizedType === 'hotel' ? endDate : undefined,
        number_of_guests: quantity,
        items: [
          {
            product_type: normalizedType,
            product_id: roomId || productId,
            product_name: roomName ? `${productTitle} - ${roomName}` : productTitle,
            quantity,
          },
        ],
        passengers: [
          {
            first_name: firstName.trim(),
            last_name: lastName.trim(),
            email: email.trim(),
            phone: phone.trim(),
            passenger_type: 'adult',
          },
        ],
        idempotency_key: idempotencyKey,
      });

      if (res?.success && res.data) {
        setConfirmedBooking(res.data);
      } else {
        setSubmitError('Booking could not be completed. Please try again.');
      }
    } catch (err) {
      setSubmitError(
        err instanceof Error
          ? err.message
          : 'Please sign in to your ShopnoJatra account to complete booking.'
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleInitiatePayment = async () => {
    if (!confirmedBooking) return;
    setPaying(true);
    setSubmitError(null);
    try {
      const idempotencyKey =
        typeof crypto !== 'undefined' && crypto.randomUUID
          ? crypto.randomUUID()
          : `pay-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

      const payRes = await customApiClient.payments.initiate({
        booking_id: confirmedBooking.id,
        amount: Number(confirmedBooking.final_price),
        currency: confirmedBooking.currency || 'BDT',
        method: paymentMethod,
        email: email.trim() || undefined,
        phone: phone.trim() || undefined,
        reference: confirmedBooking.booking_reference,
        idempotency_key: idempotencyKey,
      });

      if (payRes?.success && payRes.data) {
        setPaymentInitiated({
          transactionId: payRes.data.transaction_id ?? payRes.data.id ?? payRes.data.payment_id ?? null,
          redirectUrl: payRes.data.redirect_url,
          method: payRes.data.method || paymentMethod,
        });
      }
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Unable to initiate payment.');
    } finally {
      setPaying(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/70 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <section
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="booking-modal-title"
        className="relative max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-3xl bg-white p-6 shadow-2xl dark:bg-slate-900 sm:p-8"
        onClick={(event) => event.stopPropagation()}
      >
        <button
          type="button"
          onClick={onClose}
          aria-label="Close booking dialog"
          className="absolute right-5 top-5 rounded-full p-2 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800 dark:hover:text-white"
        >
          <XIcon className="h-5 w-5" />
        </button>

        <h2
          id="booking-modal-title"
          className="font-heading text-2xl font-bold text-navy-900 dark:text-white"
        >
          {productTitle}
        </h2>
        {roomName && (
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{roomName}</p>
        )}

        {confirmedBooking ? (
          <div className="mt-5 space-y-4 rounded-2xl border border-emerald-200 bg-emerald-50 p-5 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100">
            <span className="inline-block rounded-full bg-emerald-200 px-3 py-1 text-xs font-bold uppercase tracking-wider text-emerald-900">
              Booking Created
            </span>
            <p className="text-sm">
              Reference:{' '}
              <strong className="font-mono text-base">{confirmedBooking.booking_reference}</strong>
            </p>
            <p className="text-sm">
              Status: <strong className="capitalize">{confirmedBooking.status.replace('_', ' ')}</strong> · Authoritative Total:{' '}
              <strong>
                {confirmedBooking.currency} {Number(confirmedBooking.final_price).toLocaleString()}
              </strong>
            </p>

            {paymentInitiated ? (
              <div className="rounded-xl border border-emerald-300 bg-white/80 p-3.5 text-xs text-slate-800">
                <p className="font-bold text-emerald-800">
                  Payment Session Initialized ({paymentInitiated.method.toUpperCase()})
                </p>
                {paymentInitiated.transactionId && (
                  <p className="mt-1 font-mono">TXN: {paymentInitiated.transactionId}</p>
                )}
                {paymentInitiated.redirectUrl && (
                  <a
                    href={paymentInitiated.redirectUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-2 inline-block font-bold text-navy-900 underline"
                  >
                    Continue to Payment Gateway →
                  </a>
                )}
              </div>
            ) : (
              <div className="space-y-3 pt-1">
                <div>
                  <label className="block text-xs font-bold text-emerald-900 dark:text-emerald-200">
                    Select Payment Gateway
                  </label>
                  <select
                    value={paymentMethod}
                    onChange={(e) => setPaymentMethod(e.target.value as PaymentMethod)}
                    className="mt-1 w-full rounded-xl border border-emerald-300 bg-white px-3 py-2 text-sm text-slate-900"
                  >
                    <option value="bkash">bKash</option>
                    <option value="nagad">Nagad</option>
                    <option value="rocket">DBBL Rocket</option>
                    <option value="card">Debit / Credit Card</option>
                    <option value="stripe">Stripe International</option>
                  </select>
                </div>
                <button
                  type="button"
                  disabled={paying}
                  onClick={handleInitiatePayment}
                  className="w-full rounded-xl bg-emerald-700 px-5 py-3 text-sm font-bold text-white transition hover:bg-emerald-800 disabled:opacity-60"
                >
                  {paying ? 'Initiating secure payment...' : `Pay Now (${confirmedBooking.currency} ${Number(confirmedBooking.final_price).toLocaleString()})`}
                </button>
              </div>
            )}

            {submitError && (
              <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                {submitError}
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() =>
                  void downloadBookingTicketPdf(confirmedBooking.id, confirmedBooking.booking_reference).catch((err) =>
                    setSubmitError(err instanceof Error ? err.message : 'Unable to download ticket.')
                  )
                }
                className="flex-1 rounded-xl border border-emerald-700 px-4 py-2.5 text-xs font-bold text-emerald-900 transition hover:bg-emerald-100"
              >
                Download E-Ticket PDF
              </button>
              <Link
                href="/account/bookings"
                className="flex-1 rounded-xl bg-navy-900 px-4 py-2.5 text-center text-xs font-bold text-white transition hover:bg-navy-800"
              >
                View My Bookings
              </Link>
            </div>
          </div>
        ) : quoteLoading ? (
          <div className="mt-6 rounded-2xl bg-slate-50 p-5 text-sm text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            Fetching server-verified quote...
          </div>
        ) : isSignedIn === false ? (
          <div className="mt-5 space-y-4">
            <span className="rounded-full bg-gold-500/15 px-3 py-1 text-xs font-bold uppercase tracking-wider text-gold-700 dark:text-gold-300">
              Sign In Required for Live Quote
            </span>
            <p className="text-sm leading-6 text-slate-600 dark:text-slate-300">
              {basePriceBDT > 0
                ? `Listed starting estimate: ৳ ${basePriceBDT.toLocaleString()}. `
                : ''}
              Sign in to generate a server-verified, time-locked booking quote and complete your reservation securely.
            </p>
            <div className="flex gap-3">
              <Link
                href="/auth/login"
                className="flex-1 rounded-xl bg-navy-900 px-5 py-3 text-center text-sm font-bold text-white transition hover:bg-navy-800 dark:bg-gold-500 dark:text-navy-950"
              >
                Sign In to Continue
              </Link>
              <button
                type="button"
                onClick={onClose}
                className="rounded-xl border border-slate-300 px-4 py-3 text-sm font-semibold text-slate-700 dark:border-slate-700 dark:text-slate-200"
              >
                Cancel
              </button>
            </div>
          </div>
        ) : !quote ? (
          <div className="mt-5">
            <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold uppercase tracking-wider text-amber-900 dark:bg-amber-950 dark:text-amber-300">
              Booking checkout unavailable
            </span>
            <p className="mt-4 text-sm leading-6 text-slate-600 dark:text-slate-300">
              {basePriceBDT > 0
                ? `The listed amount of ৳ ${basePriceBDT.toLocaleString()} is an estimate, not a confirmed price. `
                : 'A confirmed price is not currently available. '}
              {quoteError || 'No personal or payment details will be collected.'}
            </p>
            <button
              type="button"
              onClick={onClose}
              className="mt-6 w-full rounded-xl bg-navy-900 px-5 py-3 text-sm font-bold text-white transition hover:bg-navy-800 dark:bg-white dark:text-navy-900"
            >
              Close
            </button>
          </div>
        ) : (
          <form onSubmit={handleConfirmBooking} className="mt-5 space-y-4">
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-sm dark:border-slate-700 dark:bg-slate-800">
              <div className="flex items-center justify-between">
                <span className="text-slate-600 dark:text-slate-300">
                  Server-Verified Quote ({quote.quantity} × {quote.currency}{' '}
                  {quote.unit_price.toLocaleString()})
                </span>
                <span className="font-semibold">
                  {quote.currency} {quote.subtotal.toLocaleString()}
                </span>
              </div>
              <div className="mt-1 flex items-center justify-between text-slate-600 dark:text-slate-300">
                <span>VAT (15%)</span>
                <span>
                  {quote.currency} {quote.taxes.toLocaleString()}
                </span>
              </div>
              <div className="mt-1 flex items-center justify-between text-slate-600 dark:text-slate-300">
                <span>Platform Service Fee</span>
                <span>
                  {quote.currency} {quote.service_fee.toLocaleString()}
                </span>
              </div>
              <div className="mt-2 flex items-center justify-between border-t border-slate-200 pt-2 text-base font-bold text-navy-900 dark:border-slate-700 dark:text-white">
                <span>Authoritative Total</span>
                <span>
                  {quote.currency} {quote.total_price.toLocaleString()}
                </span>
              </div>
              <p className="mt-1 text-[11px] text-slate-500">
                Quote expires at {new Date(quote.expires_at).toLocaleTimeString()}
              </p>
            </div>

            <div className={`grid gap-3 ${productType === 'hotel' ? 'grid-cols-3' : 'grid-cols-2'}`}>
              <div>
                <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">
                  {productType === 'hotel' ? 'Check-in' : 'Travel Date'}
                </label>
                <input
                  type="date"
                  required
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              {productType === 'hotel' && (
                <div>
                  <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">
                    Check-out
                  </label>
                  <input
                    type="date"
                    required
                    value={endDate}
                    min={startDate}
                    onChange={(e) => setEndDate(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
                  />
                </div>
              )}
              <div>
                <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">
                  Units / Guests
                </label>
                <input
                  type="number"
                  min={1}
                  max={30}
                  value={quantity}
                  onChange={(e) => setQuantity(Math.max(1, Number(e.target.value) || 1))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <input
                type="text"
                required
                placeholder="First name"
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
              <input
                type="text"
                required
                placeholder="Last name"
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <input
                type="email"
                required
                placeholder="Email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
              <input
                type="tel"
                required
                placeholder="+8801..."
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </div>

            {submitError && (
              <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                {submitError}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-xl bg-navy-900 px-5 py-3 text-sm font-bold text-white transition hover:bg-navy-800 disabled:opacity-60 dark:bg-gold-500 dark:text-navy-950"
            >
              {submitting ? 'Confirming reservation...' : `Reserve Now (${quote.currency} ${quote.total_price.toLocaleString()})`}
            </button>
          </form>
        )}
      </section>
    </div>
  );
}
