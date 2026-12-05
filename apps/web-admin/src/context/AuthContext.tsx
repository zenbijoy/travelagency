import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { AdminRole, AdminUser, AdminPermission } from '@/types';
import {
  getStoredAdminToken,
  onAdminSessionExpired,
  refreshAdminSupabaseSession,
  setStoredAdminToken,
  signInAdminWithSupabase,
  signOutAdminFromSupabase,
  VerifiedAdminMePayload,
  verifyAdminSession,
} from '@/lib/authClient';

interface AuthContextType {
  user: AdminUser | null;
  role: AdminRole;
  isLoading: boolean;
  switchRole: (newRole: AdminRole) => void;
  hasPermission: (permission: AdminPermission) => boolean;
  canAccessModule: (module: string) => boolean;
  logout: () => void;
  loginAs: (email: string, role: AdminRole) => void;
  login: (email: string, password?: string) => Promise<{ success: boolean; error?: string }>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const ALL_PERMISSIONS: AdminPermission[] = [
  'users.view',
  'users.manage',
  'agencies.view',
  'agencies.manage',
  'agencies.kyc_review',
  'hotels.view',
  'hotels.manage',
  'bookings.view',
  'bookings.manage',
  'payments.view',
  'payments.reconcile',
  'refunds.view',
  'refunds.approve',
  'refunds.reject',
  'monitoring.view',
  'monitoring.circuit_break',
  'audit.view',
  'rbac.manage',
];

const ROLE_PERMISSIONS_MAP: Record<AdminRole, AdminPermission[]> = {
  super_admin: ALL_PERMISSIONS,
  ops_admin: [
    'users.view',
    'agencies.view',
    'agencies.kyc_review',
    'hotels.view',
    'hotels.manage',
    'bookings.view',
    'bookings.manage',
    'monitoring.view',
    'audit.view',
  ],
  finance_admin: [
    'agencies.view',
    'bookings.view',
    'payments.view',
    'payments.reconcile',
    'refunds.view',
    'refunds.approve',
    'refunds.reject',
    'audit.view',
  ],
  support_admin: ['users.view', 'agencies.view', 'hotels.view', 'bookings.view', 'refunds.view'],
  readonly: ['users.view', 'agencies.view', 'hotels.view', 'bookings.view', 'monitoring.view', 'audit.view'],
};

function mapAdminRole(me: VerifiedAdminMePayload): AdminRole {
  const rawRole = (me.admin_role || me.role || '').toLowerCase();
  if (rawRole === 'super_admin' || rawRole === 'admin') return 'super_admin';
  if (rawRole === 'ops_admin' || rawRole === 'agency_manager') return 'ops_admin';
  if (rawRole === 'finance_admin') return 'finance_admin';
  if (rawRole === 'support_admin') return 'support_admin';
  return 'readonly';
}

function resolveServerPermissions(me: VerifiedAdminMePayload): AdminPermission[] {
  if (!me.is_active_admin) return [];
  if (Array.isArray(me.effective_permissions) && me.effective_permissions.length > 0) {
    return me.effective_permissions as AdminPermission[];
  }
  const overrides = me.admin_permissions || {};
  return Object.entries(overrides)
    .filter(([, allowed]) => Boolean(allowed))
    .map(([perm]) => perm as AdminPermission);
}

function toAdminUser(me: VerifiedAdminMePayload): AdminUser {
  const role = mapAdminRole(me);
  return {
    id: me.id,
    name: me.full_name || me.email || 'Platform Admin',
    email: me.email || '',
    role,
    department: 'Platform Operations',
    lastLogin: new Date().toISOString(),
    isActive: me.is_active,
    permissions: resolveServerPermissions(me),
  };
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AdminUser | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  useEffect(() => {
    const unsubscribe = onAdminSessionExpired(() => {
      setUser(null);
    });
    return unsubscribe;
  }, []);

  useEffect(() => {
    let active = true;

    async function bootstrap() {
      let token = getStoredAdminToken();
      if (!token) {
        token = await refreshAdminSupabaseSession();
      }
      if (!token) {
        if (active) setIsLoading(false);
        return;
      }

      try {
        const me = await verifyAdminSession(token);
        if (!active) return;
        if (!me.is_active_admin) {
          setStoredAdminToken(null);
          setUser(null);
          return;
        }
        setUser(toAdminUser(me));
      } catch {
        if (!active) return;
        setStoredAdminToken(null);
        setUser(null);
      } finally {
        if (active) setIsLoading(false);
      }
    }

    bootstrap();
    return () => {
      active = false;
    };
  }, []);

  const role: AdminRole = user?.role ?? 'readonly';

  const hasPermission = useCallback(
    (permission: AdminPermission) => {
      if (!user) return false;
      if (user.role === 'super_admin') return true;
      const perms = user.permissions as string[];
      if (perms.includes(permission)) return true;
      const aliases: Record<string, string[]> = {
        'agencies.manage': ['agencies.verify', 'agencies.suspend', 'agencies.reactivate'],
        'agencies.kyc_review': ['agencies.verify', 'users.verify_kyc'],
        'hotels.manage': ['hotels.verify', 'hotels.suspend', 'hotels.activate'],
        'payments.reconcile': ['payments.settle'],
        'monitoring.circuit_break': ['monitoring.view', 'rbac.manage'],
        'bookings.manage': ['bookings.modify', 'bookings.cancel'],
      };
      return (aliases[permission] || []).some((alt) => perms.includes(alt));
    },
    [user]
  );

  const canAccessModule = useCallback(
    (module: string) => {
      if (!user) return false;
      if (user.role === 'super_admin') return true;
      return user.permissions.some((p) => p.startsWith(`${module}.`));
    },
    [user]
  );

  const login = useCallback(async (email: string, password?: string) => {
    if (!password) {
      return { success: false, error: 'Password is required for administrator sign-in.' };
    }
    setIsLoading(true);
    try {
      const { token, refreshToken, me } = await signInAdminWithSupabase(email, password);
      setStoredAdminToken(token, refreshToken);
      setUser(toAdminUser(me));
      return { success: true };
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to sign in.';
      setStoredAdminToken(null);
      setUser(null);
      return { success: false, error: msg };
    } finally {
      setIsLoading(false);
    }
  }, []);

  const logout = useCallback(() => {
    setUser(null);
    void signOutAdminFromSupabase();
  }, []);

  const switchRole = useCallback((_newRole: AdminRole) => {
    console.warn('[Security] Client-side role switching is disabled; RBAC is resolved server-side.');
  }, []);

  const loginAs = useCallback((_email: string, _role: AdminRole) => {
    console.warn('[Security] Client-side impersonation is disabled.');
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        role,
        isLoading,
        switchRole,
        hasPermission,
        canAccessModule,
        logout,
        loginAs,
        login,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within an AuthProvider');
  return ctx;
};
