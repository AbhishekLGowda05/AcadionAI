"use client";

import React, { createContext, useContext, useState, useEffect } from 'react';
import authClient from '@/lib/network/auth-client';
import { useRouter, usePathname } from 'next/navigation';

export interface UserProfile {
  id?: string;
  username: string;
  role?: string;
  school_id?: string;
  is_active?: boolean;
}

interface AuthContextType {
  user: UserProfile | null;
  isLoading: boolean;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const router = useRouter();
  const pathname = usePathname();

  const fetchProfile = async () => {
    try {
      // The authClient handles the 401 refresh internally!
      const res = await authClient.get('/api/auth/me');
      setUser(res.data);
    } catch (err) {
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    // Determine if we need to fetch user on this route.
    // Skip if we are on the explicit login page or other unauthenticated bounds.
    if (!pathname.startsWith('/login')) {
      fetchProfile();
    } else {
      setIsLoading(false);
    }
  }, [pathname]);

  const logout = async () => {
    // Clear cookies. We can introduce a proxy endpoint for this, or just nuke the browser session.
    // Given HTTPOnly cookies are controlled by the server, we should make a tiny API route.
    // For now, let's just forcefully delete them via a fetch to a cleanup proxy.
    await fetch('/api/auth/logout', { method: 'POST' }).catch(() => {});
    setUser(null);
    router.push('/login');
  };

  const refreshProfile = async () => {
    await fetchProfile();
  };

  return (
    <AuthContext.Provider value={{ user, isLoading, logout, refreshProfile }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
