import React, { useState } from 'react';
import { Building2, Lock, Mail, ShieldCheck, AlertCircle } from 'lucide-react';
import { useHotelAuth } from '../../context/HotelAuthContext';

export const HotelLoginView: React.FC = () => {
  const { login, isLoading, error } = useHotelAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [localError, setLocalError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    if (!email.trim() || !password) {
      setLocalError('Please enter both your staff email and password.');
      return;
    }
    const res = await login(email, password);
    if (!res.success && res.error) {
      setLocalError(res.error);
    }
  };

  const displayError = localError || error;

  return (
    <main className="flex min-h-screen w-full items-center justify-center bg-slate-50 px-4 py-12 text-slate-900 sm:px-6">
      <section
        aria-labelledby="hotel-access-title"
        className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8"
      >
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700">
            <Building2 className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-700">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Zero-Trust Hotel PMS
            </span>
            <h1 id="hotel-access-title" className="text-xl font-bold tracking-tight text-slate-900">
              Property Staff Sign In
            </h1>
          </div>
        </div>

        <p className="mt-3 text-sm leading-6 text-slate-600">
          Sign in with your Supabase property credentials. Access and property membership are verified server-side via{' '}
          <code className="rounded bg-slate-100 px-1 py-0.5 text-xs">/api/v1/auth/me</code>.
        </p>

        {displayError && (
          <div
            role="alert"
            className="mt-4 flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{displayError}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label htmlFor="hotel-email" className="block text-sm font-medium text-slate-700">
              Staff Email
            </label>
            <div className="relative mt-1.5">
              <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                id="hotel-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="staff@hotel.com"
                className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pl-10 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
          </div>

          <div>
            <label htmlFor="hotel-password" className="block text-sm font-medium text-slate-700">
              Password
            </label>
            <div className="relative mt-1.5">
              <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                id="hotel-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pl-10 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="w-full rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isLoading ? 'Verifying session...' : 'Sign in to Hotel Portal'}
          </button>
        </form>
      </section>
    </main>
  );
};
