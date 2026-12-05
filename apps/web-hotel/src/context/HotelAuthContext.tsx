import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  getStoredHotelToken,
  onHotelSessionExpired,
  refreshHotelSupabaseSession,
  setStoredHotelToken,
  signInHotelWithSupabase,
  signOutHotelFromSupabase,
  VerifiedMePayload,
  verifyHotelSession,
} from '../lib/authClient';

export type HotelRole = 'hotel_admin' | 'hotel_staff' | 'front_desk' | 'housekeeper';

export interface HotelStaffUser {
  id: string;
  name: string;
  email: string;
  role: HotelRole;
  hotelId: string;
  hotelName: string;
  lastLogin: string;
}

interface HotelAuthContextType {
  user: HotelStaffUser | null;
  hotelId: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  login: (email: string, password: string) => Promise<{ success: boolean; error?: string }>;
  logout: () => void;
}

const HotelAuthContext = createContext<HotelAuthContextType | undefined>(undefined);

function mapHotelRole(me: VerifiedMePayload): HotelRole {
  const candidate = (me.hotel_role || me.role || '').toLowerCase();
  const valid: HotelRole[] = ['hotel_admin', 'hotel_staff', 'front_desk', 'housekeeper'];
  if (valid.includes(candidate as HotelRole)) {
    return candidate as HotelRole;
  }
  return me.is_active_admin ? 'hotel_admin' : 'hotel_staff';
}

function toHotelUser(me: VerifiedMePayload): HotelStaffUser {
  return {
    id: me.id,
    name: me.full_name || me.email || 'Hotel Staff',
    email: me.email || '',
    role: mapHotelRole(me),
    hotelId: me.hotel_id || '',
    hotelName: me.hotel_name || 'Verified Property',
    lastLogin: new Date().toISOString(),
  };
}

export const HotelAuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<HotelStaffUser | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const unsubscribe = onHotelSessionExpired(() => {
      setUser(null);
      setError('Your hotel session expired. Please sign in again.');
    });
    return unsubscribe;
  }, []);

  useEffect(() => {
    let active = true;

    async function bootstrap() {
      let token = getStoredHotelToken();
      if (!token) {
        token = await refreshHotelSupabaseSession();
      }
      if (!token) {
        if (active) setIsLoading(false);
        return;
      }

      try {
        const me = await verifyHotelSession(token);
        if (!active) return;
        if (!me.hotel_id) {
          setStoredHotelToken(null);
          setUser(null);
          return;
        }
        setUser(toHotelUser(me));
      } catch (err) {
        if (!active) return;
        setStoredHotelToken(null);
        setUser(null);
        setError(err instanceof Error ? err.message : null);
      } finally {
        if (active) setIsLoading(false);
      }
    }

    bootstrap();
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    setError(null);
    setIsLoading(true);
    try {
      const { token, refreshToken, me } = await signInHotelWithSupabase(email, password);
      setStoredHotelToken(token, refreshToken);
      setUser(toHotelUser(me));
      return { success: true };
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to sign in.';
      setStoredHotelToken(null);
      setUser(null);
      setError(msg);
      return { success: false, error: msg };
    } finally {
      setIsLoading(false);
    }
  }, []);

  const logout = useCallback(() => {
    setUser(null);
    setError(null);
    void signOutHotelFromSupabase();
  }, []);

  return (
    <HotelAuthContext.Provider
      value={{
        user,
        hotelId: user?.hotelId || null,
        isAuthenticated: Boolean(user && user.hotelId),
        isLoading,
        error,
        login,
        logout,
      }}
    >
      {children}
    </HotelAuthContext.Provider>
  );
};

export const useHotelAuth = () => {
  const context = useContext(HotelAuthContext);
  if (!context) throw new Error('useHotelAuth must be used within a HotelAuthProvider');
  return context;
};
