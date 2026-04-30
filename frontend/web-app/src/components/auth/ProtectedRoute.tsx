'use client';

import { useEffect } from 'react';
import type { ReactNode } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { useAppDispatch, useAppSelector } from '@/store';
import { forceLogout } from '@/store/auth/authSlice';

const ROLE_ACCESS: Record<string, string[]> = {
  admin: ['*'],
  superadmin: ['*'],
  accountant: ['/finance', '/reports'],
  frontdesk: ['/dashboard', '/messages', '/events', '/announcements'],
};

function hasAccess(role: string, pathname: string) {
  const allowedPaths = ROLE_ACCESS[role] ?? [];
  if (allowedPaths.includes('*')) return true;
  if (pathname === '/') {
    return role === 'admin' || role === 'superadmin' || role === 'frontdesk';
  }
  return allowedPaths.some((path) => pathname.startsWith(path));
}

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const dispatch = useAppDispatch();
  const router = useRouter();
  const pathname = usePathname();
  const { user, status } = useAppSelector((state) => state.auth);

  useEffect(() => {
    if (!user && status !== 'loading') {
      router.push('/login');
    }
  }, [router, status, user]);

  useEffect(() => {
    if (user && !user.role) {
      dispatch(forceLogout());
      router.push('/');
    }
  }, [dispatch, router, user]);

  useEffect(() => {
    if (user?.role && !hasAccess(user.role, pathname)) {
      router.push('/');
    }
  }, [pathname, router, user]);

  if (!user && status === 'loading') {
    return null;
  }

  if (!user && status !== 'loading') {
    return null;
  }

  if (user && (!user.role || !hasAccess(user.role, pathname))) {
    return null;
  }

  return <>{children}</>;
}
