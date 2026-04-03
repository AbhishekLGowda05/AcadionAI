import { AxiosError, InternalAxiosRequestConfig } from 'axios';
import apiClient from '@/lib/api/client';
import { forceLogout, refreshTokenThunk } from '@/store/auth/authSlice';
import type { AppDispatch, RootState } from '@/store';

type AppStore = {
  getState: () => RootState;
  dispatch: AppDispatch;
};

type RetryConfig = InternalAxiosRequestConfig & { _retry?: boolean };

let isRefreshing = false;
let failedQueue: Array<{
  resolve: (token: string) => void;
  reject: (error: unknown) => void;
}> = [];

const processQueue = (error: unknown, token: string | null = null) => {
  failedQueue.forEach(({ resolve, reject }) => {
    if (error) reject(error);
    else resolve(token as string);
  });
  failedQueue = [];
};

export function setupInterceptors(store: AppStore) {
  apiClient.interceptors.request.use((config) => {
    const publicPaths = [
      '/auth/login',
      '/auth/refresh',
      '/auth/forgot-password',
      '/auth/verify-otp',
      '/auth/reset-password',
    ];

    const isPublic = publicPaths.some((p) => config.url?.includes(p));
    if (!isPublic) {
      const token = store.getState().auth.accessToken;
      if (token) {
        config.headers.Authorization = `Bearer ${token}`;
      }
    }
    return config;
  });

  apiClient.interceptors.response.use(
    (response) => response,
    async (error: AxiosError) => {
      const originalRequest = error.config as RetryConfig;
      if (error.response?.status !== 401 || originalRequest?._retry) {
        return Promise.reject(error);
      }

      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        }).then((token) => {
          originalRequest.headers.Authorization = `Bearer ${token}`;
          return apiClient(originalRequest);
        });
      }

      originalRequest._retry = true;
      isRefreshing = true;
      const refreshToken = store.getState().auth.refreshToken;

      if (!refreshToken) {
        store.dispatch(forceLogout());
        isRefreshing = false;
        return Promise.reject(error);
      }

      try {
        const result = await store.dispatch(refreshTokenThunk(refreshToken));
        if (refreshTokenThunk.fulfilled.match(result)) {
          const newToken = result.payload.access_token;
          processQueue(null, newToken);
          originalRequest.headers.Authorization = `Bearer ${newToken}`;
          return apiClient(originalRequest);
        }
        processQueue(error);
        store.dispatch(forceLogout());
        return Promise.reject(error);
      } catch (err) {
        processQueue(err);
        store.dispatch(forceLogout());
        return Promise.reject(err);
      } finally {
        isRefreshing = false;
      }
    }
  );
}
