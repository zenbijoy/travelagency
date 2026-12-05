import React, { useState } from 'react';
import { Briefcase, Lock, Mail, ShieldCheck, AlertCircle } from 'lucide-react';
import { useAgency } from '../../context/AgencyContext';

export const AgencyLoginView: React.FC = () => {
  const { login, isLoading, authError } = useAgency();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [localError, setLocalError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    if (!email.trim() || !password) {
      setLocalError('Please enter both your agency email and password.');
      return;
    }
    const res = await login(email, password);
    if (!res.success && res.error) {
      setLocalError(res.error);
    }
  };

  const displayError = localError || authError;

  return (
    <main className="flex min-h-screen w-full items-center justify-center bg-slate-50 px-4 py-12 text-slate-900 sm:px-6">
      <section
        aria-labelledby="agency-access-title"
        className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8"
      >
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-teal-50 text-teal-700">
            <Briefcase className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-teal-700">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Zero-Trust Agency Portal
            </span>
            <h1 id="agency-access-title" className="text-xl font-bold tracking-tight text-slate-900">
              Partner Agency Sign In
            </h1>
          </div>
        </div>

        <p className="mt-3 text-sm leading-6 text-slate-600">
          Sign in with your Supabase partner credentials. Tenant membership and permissions are resolved server-side via{' '}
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
            <label htmlFor="agency-email" className="block text-sm font-medium text-slate-700">
              Agency Email
            </label>
            <div className="relative mt-1.5">
              <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                id="agency-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="partner@agency.com"
                className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pl-10 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20"
              />
            </div>
          </div>

          <div>
            <label htmlFor="agency-password" className="block text-sm font-medium text-slate-700">
              Password
            </label>
            <div className="relative mt-1.5">
              <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                id="agency-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pl-10 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="w-full rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isLoading ? 'Verifying agency session...' : 'Sign in to Agency Portal'}
          </button>
        </form>
      </section>
    </main>
  );
};
