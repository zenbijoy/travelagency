import {
  ApiClientError,
  CurrentUserResponse,
  ShopnoJatraClient,
} from '@shopnojatra/api-client';

const env = (import.meta as unknown as { env?: Record<string, string | undefined> }).env ?? {};

export const API_BASE_URL =
  env.VITE_API_BASE_URL ||
  env.VITE_API_URL ||
  (typeof window !== 'undefined' &&
  window.location.hostname !== 'localhost' &&
  window.location.hostname !== '127.0.0.1'
    ? window.location.origin
    : 'http://localhost:8000');

const SUPABASE_URL = env.VITE_SUPABASE_URL || '';
const SUPABASE_ANON_KEY = env.VITE_SUPABASE_ANON_KEY || '';
const TOKEN_STORAGE_KEY = 'sj_agency_access_token';
const REFRESH_STORAGE_KEY = 'sj_agency_refresh_token';
const TENANT_STORAGE_KEY = 'sj_agency_active_tenant_id';

type SessionExpiredListener = () => void;
const sessionExpiredListeners = new Set<SessionExpiredListener>();

export function onAgencySessionExpired(listener: SessionExpiredListener): () => void {
  sessionExpiredListeners.add(listener);
  return () => sessionExpiredListeners.delete(listener);
}

export function notifyAgencySessionExpired(): void {
  sessionExpiredListeners.forEach((cb) => {
    try {
      cb();
    } catch {
      // Ignore listener errors
    }
  });
}

export function isJwtExpired(token: string, skewSeconds = 15): boolean {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return true;
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4);
    const payload = JSON.parse(atob(padded)) as { exp?: number };
    if (typeof payload.exp !== 'number') return false;
    return Date.now() >= (payload.exp - skewSeconds) * 1000;
  } catch {
    return true;
  }
}

export function getStoredAgencyToken(): string | null {
  try {
    const token = window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
    if (!token) return null;
    if (isJwtExpired(token, 0)) {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
      notifyAgencySessionExpired();
      return null;
    }
    return token;
  } catch {
    return null;
  }
}

export function setStoredAgencyToken(token: string | null, refreshToken?: string | null): void {
  try {
    if (token) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
      if (refreshToken) {
        window.sessionStorage.setItem(REFRESH_STORAGE_KEY, refreshToken);
      }
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
      window.sessionStorage.removeItem(REFRESH_STORAGE_KEY);
      window.sessionStorage.removeItem(TENANT_STORAGE_KEY);
    }
  } catch {
    // Ignore storage access errors in restricted browser contexts.
  }
}

export function getActiveAgencyTenantId(): string | null {
  try {
    return window.sessionStorage.getItem(TENANT_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setActiveAgencyTenantId(tenantId: string | null): void {
  try {
    if (tenantId) {
      window.sessionStorage.setItem(TENANT_STORAGE_KEY, tenantId);
    } else {
      window.sessionStorage.removeItem(TENANT_STORAGE_KEY);
    }
  } catch {
    // Ignore storage access errors
  }
}

export async function refreshAgencySupabaseSession(): Promise<string | null> {
  if (!SUPABASE_URL || !SUPABASE_ANON_KEY) return null;
  let refreshToken: string | null = null;
  try {
    refreshToken = window.sessionStorage.getItem(REFRESH_STORAGE_KEY);
  } catch {
    return null;
  }
  if (!refreshToken) return null;

  try {
    const res = await fetch(
      `${SUPABASE_URL.replace(/\/+$/, '')}/auth/v1/token?grant_type=refresh_token`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          apikey: SUPABASE_ANON_KEY,
        },
        body: JSON.stringify({ refresh_token: refreshToken }),
      }
    );
    if (!res.ok) {
      setStoredAgencyToken(null);
      notifyAgencySessionExpired();
      return null;
    }
    const json = await res.json().catch(() => ({}));
    if (!json?.access_token) {
      setStoredAgencyToken(null);
      notifyAgencySessionExpired();
      return null;
    }
    const newToken = String(json.access_token);
    const newRefresh = json.refresh_token ? String(json.refresh_token) : refreshToken;
    setStoredAgencyToken(newToken, newRefresh);
    return newToken;
  } catch {
    return null;
  }
}

const baseAgencyClient = new ShopnoJatraClient({
  baseUrl: API_BASE_URL,
  getToken: async () => {
    const token = getStoredAgencyToken();
    if (token && !isJwtExpired(token, 30)) {
      return token;
    }
    return await refreshAgencySupabaseSession();
  },
});

export const agencyApiClient = new Proxy(baseAgencyClient, {
  get(target, prop, receiver) {
    const activeTenantId = getActiveAgencyTenantId();
    if (prop === 'request') {
      return <T>(endpoint: string, options: RequestInit & { params?: Record<string, unknown>; idempotencyKey?: string } = {}) => {
        const mergedHeaders: Record<string, string> = {
          ...((options.headers as Record<string, string>) || {}),
          ...(activeTenantId ? { 'X-Tenant-Id': activeTenantId } : {}),
        };
        return target.request<T>(endpoint, { ...options, headers: mergedHeaders });
      };
    }
    return Reflect.get(target, prop, receiver);
  },
});

export type VerifiedAgencyMePayload = CurrentUserResponse;

export async function verifyAgencySession(token: string): Promise<VerifiedAgencyMePayload> {
  const client = new ShopnoJatraClient({
    baseUrl: API_BASE_URL,
    getToken: () => token,
  });
  try {
    const res = await client.auth.me();
    if (!res?.success || !res.data) {
      throw new Error('Unable to verify server session.');
    }
    const me = res.data;
    const hasAgencyMembership = Boolean(me.agency_id);
    const hasTenantMembership = Array.isArray(me.tenant_memberships) && me.tenant_memberships.length > 0;
    if (!hasAgencyMembership && !hasTenantMembership && !me.is_active_admin) {
      throw new Error('This account does not have an active travel agency or tenant membership.');
    }
    return me;
  } catch (err) {
    if (err instanceof ApiClientError && err.status === 401) {
      setStoredAgencyToken(null);
      notifyAgencySessionExpired();
      throw new Error('Your agency session has expired. Please sign in again.');
    }
    throw err;
  }
}

export async function signInAgencyWithSupabase(
  email: string,
  password: string
): Promise<{ token: string; refreshToken: string | null; me: VerifiedAgencyMePayload }> {
  if (!SUPABASE_URL || !SUPABASE_ANON_KEY) {
    throw new Error(
      'Supabase environment variables (VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY) are not configured.'
    );
  }

  const authRes = await fetch(
    `${SUPABASE_URL.replace(/\/+$/, '')}/auth/v1/token?grant_type=password`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        apikey: SUPABASE_ANON_KEY,
      },
      body: JSON.stringify({ email: email.trim(), password }),
    }
  );

  const authJson = await authRes.json().catch(() => ({}));
  if (!authRes.ok || !authJson?.access_token) {
    throw new Error(authJson?.error_description || authJson?.msg || 'Invalid email or password.');
  }

  const token = String(authJson.access_token);
  const refreshToken = authJson.refresh_token ? String(authJson.refresh_token) : null;
  const me = await verifyAgencySession(token);

  return { token, refreshToken, me };
}

export async function signOutAgencyFromSupabase(): Promise<void> {
  const token = getStoredAgencyToken();
  setStoredAgencyToken(null);
  if (token && SUPABASE_URL && SUPABASE_ANON_KEY) {
    try {
      await fetch(`${SUPABASE_URL.replace(/\/+$/, '')}/auth/v1/logout`, {
        method: 'POST',
        headers: {
          apikey: SUPABASE_ANON_KEY,
          Authorization: `Bearer ${token}`,
        },
      });
    } catch {
      // Best-effort remote logout; local session is already cleared.
    }
  }
}
