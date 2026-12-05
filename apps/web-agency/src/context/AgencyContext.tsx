import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import {
  AgencyPermission,
  AgencyRole,
  AgencyTenant,
  ROLE_PERMISSIONS,
} from '../types';
import {
  getActiveAgencyTenantId,
  getStoredAgencyToken,
  onAgencySessionExpired,
  refreshAgencySupabaseSession,
  setActiveAgencyTenantId,
  setStoredAgencyToken,
  signInAgencyWithSupabase,
  signOutAgencyFromSupabase,
  VerifiedAgencyMePayload,
  verifyAgencySession,
} from '../lib/authClient';

export interface ToastMessage {
  id: string;
  type: 'success' | 'error' | 'info';
  title: string;
  message?: string;
}

interface AgencyContextType {
  isAuthenticated: boolean;
  isLoading: boolean;
  authError: string | null;
  login: (email: string, password: string) => Promise<{ success: boolean; error?: string }>;
  logout: () => void;

  // Server-resolved Tenant Context
  currentTenant: AgencyTenant;
  tenants: AgencyTenant[];
  activeTenantId: string | null;
  switchTenant: (tenantId: string) => void;

  // Server-resolved RBAC & User
  activeRole: AgencyRole;
  switchRole: (role: AgencyRole) => void;
  hasPermission: (permission: AgencyPermission) => boolean;
  currentUser: {
    id: string;
    name: string;
    email: string;
    avatarUrl: string;
  };

  // Toast
  toasts: ToastMessage[];
  showToast: (toast: Omit<ToastMessage, 'id'>) => void;
  dismissToast: (id: string) => void;
}

const UNVERIFIED_TENANT: AgencyTenant = {
  id: '',
  name: 'Unverified Workspace',
  slug: 'unverified',
  tradeLicenseNumber: 'Pending Verification',
  tin: '',
  kycStatus: 'pending',
  commissionTier: 'Standard',
  balanceBDT: 0,
  pendingPayoutBDT: 0,
  currency: 'BDT',
  phone: '',
  email: '',
  address: '',
};

const AgencyContext = createContext<AgencyContextType | undefined>(undefined);

function mapAgencyRole(me: VerifiedAgencyMePayload, activeMembershipRole?: string): AgencyRole {
  if (me.is_active_admin) return 'AGENCY_OWNER';
  const raw = (me.agency_role || activeMembershipRole || '').toUpperCase();
  if (raw === 'AGENCY_OWNER' || raw === 'OWNER') return 'AGENCY_OWNER';
  if (raw === 'AGENCY_MANAGER' || raw === 'ADMIN' || raw === 'MANAGER') return 'AGENCY_MANAGER';
  if (raw === 'AGENCY_FINANCE' || raw === 'FINANCE') return 'AGENCY_FINANCE';
  return 'AGENCY_AGENT';
}

function resolveTenantsFromMe(me: VerifiedAgencyMePayload): AgencyTenant[] {
  const list: AgencyTenant[] = [];

  if (Array.isArray(me.tenant_memberships)) {
    for (const m of me.tenant_memberships) {
      list.push({
        id: m.tenant_id,
        name: m.name,
        slug: m.slug,
        tradeLicenseNumber: 'Server Verified Tenant',
        tin: '',
        kycStatus: 'verified',
        commissionTier: 'Standard',
        balanceBDT: 0,
        pendingPayoutBDT: 0,
        currency: 'BDT',
        phone: '',
        email: me.email || '',
        address: '',
      });
    }
  }

  if (list.length === 0 && me.agency_id) {
    list.push({
      id: me.agency_id,
      name: me.agency_name || 'Connected Travel Agency',
      slug: (me.agency_name || 'agency').toLowerCase().replace(/[^a-z0-9]+/g, '-'),
      tradeLicenseNumber: 'Server Verified Agency',
      tin: '',
      kycStatus: 'verified',
      commissionTier: 'Standard',
      balanceBDT: 0,
      pendingPayoutBDT: 0,
      currency: 'BDT',
      phone: '',
      email: me.email || '',
      address: '',
    });
  }

  return list;
}

export const AgencyProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [me, setMe] = useState<VerifiedAgencyMePayload | null>(null);
  const [activeTenantId, setActiveTenantIdState] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const applyVerifiedSession = useCallback((verified: VerifiedAgencyMePayload) => {
    const resolvedTenants = resolveTenantsFromMe(verified);
    const storedTenantId = getActiveAgencyTenantId();
    const validStored = resolvedTenants.find((t) => t.id === storedTenantId)?.id;
    const defaultTenantId =
      validStored ||
      (verified.active_tenant_id && resolvedTenants.some((t) => t.id === verified.active_tenant_id)
        ? verified.active_tenant_id
        : resolvedTenants[0]?.id || null);

    setActiveAgencyTenantId(defaultTenantId);
    setActiveTenantIdState(defaultTenantId);
    setMe(verified);
  }, []);

  useEffect(() => {
    const unsubscribe = onAgencySessionExpired(() => {
      setMe(null);
      setActiveTenantIdState(null);
      setAuthError('Your agency session expired. Please sign in again.');
    });
    return unsubscribe;
  }, []);

  useEffect(() => {
    let active = true;

    async function bootstrap() {
      let token = getStoredAgencyToken();
      if (!token) {
        token = await refreshAgencySupabaseSession();
      }
      if (!token) {
        if (active) setIsLoading(false);
        return;
      }

      try {
        const verified = await verifyAgencySession(token);
        if (!active) return;
        applyVerifiedSession(verified);
      } catch (err) {
        if (!active) return;
        setStoredAgencyToken(null);
        setMe(null);
        setActiveTenantIdState(null);
        setAuthError(err instanceof Error ? err.message : null);
      } finally {
        if (active) setIsLoading(false);
      }
    }

    bootstrap();
    return () => {
      active = false;
    };
  }, [applyVerifiedSession]);

  const showToast = useCallback((toast: Omit<ToastMessage, 'id'>) => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`;
    setToasts((prev) => [...prev, { ...toast, id }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const login = useCallback(
    async (email: string, password: string) => {
      setAuthError(null);
      setIsLoading(true);
      try {
        const { token, refreshToken, me: verified } = await signInAgencyWithSupabase(
          email,
          password
        );
        setStoredAgencyToken(token, refreshToken);
        applyVerifiedSession(verified);
        return { success: true };
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Unable to sign in.';
        setStoredAgencyToken(null);
        setMe(null);
        setActiveTenantIdState(null);
        setAuthError(msg);
        return { success: false, error: msg };
      } finally {
        setIsLoading(false);
      }
    },
    [applyVerifiedSession]
  );

  const logout = useCallback(() => {
    setMe(null);
    setActiveTenantIdState(null);
    setAuthError(null);
    void signOutAgencyFromSupabase();
  }, []);

  const tenants = useMemo(() => (me ? resolveTenantsFromMe(me) : []), [me]);

  const currentTenant = useMemo(() => {
    if (!me || tenants.length === 0) return UNVERIFIED_TENANT;
    return tenants.find((t) => t.id === activeTenantId) || tenants[0];
  }, [me, tenants, activeTenantId]);

  // Only allow switching between server-verified tenant memberships returned by /api/v1/auth/me
  const switchTenant = useCallback(
    (tenantId: string) => {
      const target = tenants.find((t) => t.id === tenantId);
      if (!target) {
        showToast({
          type: 'error',
          title: 'Action Prohibited',
          message: 'You can only switch to an active tenant verified by /api/v1/auth/me.',
        });
        return;
      }
      setActiveAgencyTenantId(target.id);
      setActiveTenantIdState(target.id);
    },
    [tenants, showToast]
  );

  // Enforce server-side RBAC: prohibit client role escalation
  const switchRole = useCallback(
    (_newRole: AgencyRole) => {
      console.warn('Client-side role escalation is prohibited by ShopnoJatra Zero-Trust RBAC policy.');
      showToast({
        type: 'error',
        title: 'Action Prohibited',
        message: 'Role permissions are assigned and verified server-side.',
      });
    },
    [showToast]
  );

  const activeRole: AgencyRole = useMemo(() => {
    if (!me) return 'AGENCY_AGENT';
    const membership = me.tenant_memberships?.find((m) => m.tenant_id === currentTenant.id);
    return mapAgencyRole(me, membership?.role);
  }, [me, currentTenant.id]);

  const hasPermission = useCallback(
    (permission: AgencyPermission): boolean => {
      if (!me) return false;
      const allowed = ROLE_PERMISSIONS[activeRole] || [];
      return allowed.includes(permission);
    },
    [me, activeRole]
  );

  const currentUser = useMemo(() => {
    return {
      id: me?.id || '',
      name: me?.full_name || me?.email || 'Agency Partner',
      email: me?.email || '',
      avatarUrl: '',
    };
  }, [me]);

  const isAuthenticated = Boolean(
    me && (me.agency_id || (me.tenant_memberships && me.tenant_memberships.length > 0) || me.is_active_admin)
  );

  const value = useMemo(
    () => ({
      isAuthenticated,
      isLoading,
      authError,
      login,
      logout,
      currentTenant,
      tenants,
      activeTenantId,
      switchTenant,
      activeRole,
      switchRole,
      hasPermission,
      currentUser,
      toasts,
      showToast,
      dismissToast,
    }),
    [
      isAuthenticated,
      isLoading,
      authError,
      login,
      logout,
      currentTenant,
      tenants,
      activeTenantId,
      switchTenant,
      activeRole,
      switchRole,
      hasPermission,
      currentUser,
      toasts,
      showToast,
      dismissToast,
    ]
  );

  return <AgencyContext.Provider value={value}>{children}</AgencyContext.Provider>;
};

export function useAgency() {
  const context = useContext(AgencyContext);
  if (!context) {
    throw new Error('useAgency must be used within an AgencyProvider');
  }
  return context;
}
