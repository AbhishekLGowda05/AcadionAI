'use client';

import { useEffect, useRef } from 'react';
import { useAppDispatch, useAppSelector } from '@/store';
import { refreshTokenThunk } from '@/store/auth/authSlice';

export function AuthBootstrap() {
  const dispatch = useAppDispatch();
  const refreshToken = useAppSelector((state) => state.auth.refreshToken);
  const hasBootstrapped = useRef(false);

  useEffect(() => {
    if (hasBootstrapped.current) return;
    hasBootstrapped.current = true;
    if (refreshToken) {
      dispatch(refreshTokenThunk(refreshToken));
    }
  }, [dispatch, refreshToken]);

  return null;
}
