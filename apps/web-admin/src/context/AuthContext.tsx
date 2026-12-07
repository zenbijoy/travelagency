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
  'users.create',
  'users.edit',
  'users.delete',
  'users.ban',
  'users.suspend',
  'users.verify_kyc',
  'agencies.view',
  'agencies.create',
  'agencies.edit',
  'agencies.delete',
  'agencies.verify',
  'agencies.suspend',
  'agencies.reject',
  'agencies.reactivate',
  'agencies.kyc_review',
  'hotels.view',
  'hotels.create',
  'hotels.edit',
  'hotels.delete',
  'hotels.verify',
  'hotels.suspend',
  'hotels.activate',
  'hotels.pricing',
  'flights.view',
  'flights.create',
  'flights.edit',
  'flights.delete',
  'flights.manage',
  'tours.view',
  'tours.create',
  'tours.edit',
  'tours.delete',
  'tours.manage',
  'vehicles.view',
  'vehicles.create',
  'vehicles.edit',
  'vehicles.delete',
  'vehicles.manage',
  'marketplace.view',
  'marketplace.create',
  'marketplace.edit',
  'marketplace.delete',
  'marketplace.verify',
  'bookings.view',
  'bookings.create',
  'bookings.edit',
  'bookings.delete',
  'bookings.modify',
  'bookings.cancel',
  'destinations.view',
  'destinations.create',
  'destinations.edit',
  'destinations.delete',
  'destinations.manage',
  'marketing.view',
  'marketing.create',
  'marketing.edit',
  'marketing.delete',
  'marketing.campaigns',
  'coupons.view',
  'coupons.create',
  'coupons.edit',
  'coupons.delete',
  'coupons.manage',
  'campaigns.view',
  'campaigns.manage',
  'ads.manage',
  'reviews.view',
  'reviews.create',
  'reviews.edit',
  'reviews.delete',
  'reviews.moderate',
  'support.view',
  'support.create',
  'support.edit',
  'support.delete',
  'support.manage',
  'notifications.send',
  'payments.view',
  'payments.create',
  'payments.edit',
  'payments.delete',
  'payments.reconcile',
  'payments.settle',
  'refunds.view',
  'refunds.create',
  'refunds.edit',
  'refunds.delete',
  'refunds.approve',
  'refunds.reject',
  'refunds.hold',
  'commissions.view',
  'commissions.create',
  'commissions.edit',
  'commissions.delete',
  'commissions.update',
  'commissions.payout',
  'monitoring.view',
  'monitoring.create',
  'monitoring.edit',
  'monitoring.delete',
  'monitoring.circuit_break',
  'fraud.view',
  'fraud.manage',
  'reports.view',
  'reports.create',
  'reports.edit',
  'reports.delete',
  'reports.export',
  'audit.view',
  'audit.create',
  'audit.edit',
  'audit.delete',
  'settings.view',
  'settings.create',
  'settings.edit',
  'settings.delete',
  'settings.manage',
  'rbac.view',
  'rbac.create',
  'rbac.edit',
  'rbac.delete',
  'rbac.manage',
];

const ROLE_PERMISSIONS_MAP: Record<AdminRole, AdminPermission[]> = {
  super_admin: ALL_PERMISSIONS,
  main_admin: ALL_PERMISSIONS.filter((p) => !p.startsWith('rbac.') && p !== 'settings.manage'),
  ops_admin: [
    'users.view', 'users.verify_kyc', 'users.suspend',
    'agencies.view', 'agencies.create', 'agencies.edit', 'agencies.verify', 'agencies.suspend', 'agencies.reject', 'agencies.reactivate',
    'hotels.view', 'hotels.verify', 'hotels.suspend', 'hotels.activate',
    'tours.view', 'tours.manage',
    'vehicles.view', 'vehicles.manage',
    'bookings.view', 'bookings.edit', 'bookings.modify', 'bookings.cancel',
    'refunds.view', 'refunds.hold',
    'support.view', 'support.manage',
    'monitoring.view', 'audit.view',
  ],
  booking_admin: [
    'users.view', 'agencies.view', 'hotels.view',
    'bookings.view', 'bookings.edit', 'bookings.modify', 'bookings.cancel',
    'refunds.view', 'monitoring.view', 'audit.view',
  ],
  flight_admin: [
    'users.view', 'agencies.view',
    'flights.view', 'flights.create', 'flights.edit', 'flights.delete', 'flights.manage',
    'bookings.view', 'monitoring.view', 'audit.view',
  ],
  hotel_admin: [
    'users.view', 'agencies.view',
    'hotels.view', 'hotels.create', 'hotels.edit', 'hotels.delete', 'hotels.verify', 'hotels.suspend', 'hotels.activate', 'hotels.pricing',
    'bookings.view', 'audit.view',
  ],
  tour_admin: [
    'users.view', 'agencies.view',
    'tours.view', 'tours.create', 'tours.edit', 'tours.delete', 'tours.manage',
    'vehicles.view', 'vehicles.manage',
    'bookings.view', 'audit.view',
  ],
  agency_admin: [
    'users.view',
    'agencies.view', 'agencies.create', 'agencies.edit', 'agencies.delete', 'agencies.verify', 'agencies.suspend', 'agencies.reject', 'agencies.reactivate',
    'hotels.view',
    'marketplace.view', 'marketplace.create', 'marketplace.edit', 'marketplace.delete', 'marketplace.verify',
    'bookings.view', 'commissions.view',
    'audit.view',
  ],
  finance_admin: [
    'users.view', 'agencies.view', 'hotels.view', 'bookings.view',
    'refunds.view', 'refunds.approve', 'refunds.reject', 'refunds.hold',
    'payments.view', 'payments.reconcile', 'payments.settle',
    'commissions.view', 'commissions.edit', 'commissions.payout',
    'reports.view', 'reports.export', 'audit.view',
  ],
  accountant_admin: [
    'users.view', 'agencies.view', 'hotels.view', 'bookings.view',
    'payments.view',
    'commissions.view', 'commissions.edit', 'commissions.payout',
    'refunds.view',
    'reports.view', 'reports.export', 'audit.view',
  ],
  marketing_admin: [
    'users.view', 'destinations.view', 'destinations.create', 'destinations.edit', 'destinations.delete', 'destinations.manage',
    'marketing.view', 'marketing.create', 'marketing.edit', 'marketing.delete', 'marketing.campaigns', 'coupons.view', 'coupons.create', 'coupons.edit', 'coupons.delete', 'coupons.manage', 'campaigns.view', 'campaigns.manage', 'ads.manage',
    'notifications.send', 'reports.view',
  ],
  content_admin: [
    'destinations.view', 'destinations.create', 'destinations.edit', 'destinations.delete', 'destinations.manage',
    'reviews.view', 'reviews.create', 'reviews.edit', 'reviews.delete', 'reviews.moderate',
    'marketing.view', 'hotels.view', 'marketplace.view',
  ],
  support_admin: [
    'users.view', 'users.verify_kyc', 'users.suspend',
    'agencies.view', 'hotels.view', 'marketplace.view',
    'bookings.view', 'bookings.edit', 'bookings.modify', 'bookings.cancel',
    'refunds.view', 'refunds.hold',
    'reviews.view', 'reviews.moderate',
    'support.view', 'support.create', 'support.edit', 'support.delete', 'support.manage', 'notifications.send',
    'monitoring.view', 'audit.view',
  ],
  fraud_admin: [
    'users.view', 'users.suspend',
    'agencies.view', 'hotels.view', 'marketplace.view',
    'bookings.view', 'bookings.edit', 'bookings.modify', 'bookings.cancel',
    'refunds.view', 'refunds.approve', 'refunds.reject', 'refunds.hold',
    'payments.view',
    'fraud.view', 'fraud.manage',
    'monitoring.view', 'audit.view',
  ],
  readonly: [
    'users.view', 'agencies.view', 'hotels.view', 'marketplace.view',
    'flights.view', 'tours.view',
    'bookings.view', 'refunds.view', 'payments.view', 'commissions.view',
    'destinations.view', 'marketing.view', 'reviews.view', 'support.view',
    'monitoring.view', 'fraud.view', 'reports.view', 'audit.view', 'settings.view',
  ],
  custom_role: [],
};

function mapAdminRole(me: VerifiedAdminMePayload): AdminRole {
  const rawRole = (me.admin_role || me.role || '').toLowerCase();
  const roleMap: Record<string, AdminRole> = {
    super_admin: 'super_admin',
    admin: 'super_admin',
    main_admin: 'main_admin',
    ops_admin: 'ops_admin',
    agency_manager: 'ops_admin',
    booking_admin: 'booking_admin',
    flight_admin: 'flight_admin',
    hotel_admin: 'hotel_admin',
    tour_admin: 'tour_admin',
    agency_admin: 'agency_admin',
    finance_admin: 'finance_admin',
    accountant_admin: 'accountant_admin',
    marketing_admin: 'marketing_admin',
    content_admin: 'content_admin',
    support_admin: 'support_admin',
    fraud_admin: 'fraud_admin',
    readonly: 'readonly',
    custom_role: 'custom_role',
  };
  return roleMap[rawRole] ?? 'readonly';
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
      if (module === 'dashboard') return true;
      if (module === 'kyc') {
        return user.permissions.some((p) => p.startsWith('agencies.') || p === 'users.verify_kyc');
      }
      if (module === 'tourism-images') {
        return user.role === 'ops_admin';
      }
      if (module === 'transactions' || module === 'gateways') {
        return user.permissions.some((p) => p.startsWith('payments.') || p.startsWith('bookings.'));
      }
      if (module === 'suppliers') {
        return user.permissions.some((p) => p.startsWith('monitoring.') || p === 'rbac.manage');
      }
      if (module === 'roles') {
        return user.permissions.includes('rbac.manage');
      }
      if (module === 'analytics') {
        return user.permissions.some((p) => p.startsWith('reports.'));
      }
      if (module === 'guides') {
        return user.permissions.some((p) => p.startsWith('marketplace.'));
      }
      if (module === 'cms') {
        return user.permissions.some((p) => p.startsWith('destinations.'));
      }
      if (module === 'fraud') {
        return user.permissions.some((p) => p.startsWith('fraud.') || p.startsWith('monitoring.'));
      }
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
