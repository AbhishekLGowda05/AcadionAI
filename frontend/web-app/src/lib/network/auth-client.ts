import axios, { AxiosInstance, AxiosError, InternalAxiosRequestConfig } from 'axios';

// Create a configured Axios instance
const authClient: AxiosInstance = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000',
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json',
  },
  withCredentials: true, // Crucial: Ensures cookies (like HttpOnly refreshing tokens) are sent automatically
});

// Variables to handle concurrent 401 refresh requests
let isRefreshing = false;
let failedQueue: Array<{
  resolve: (value?: unknown) => void;
  reject: (reason?: any) => void;
}> = [];

// Helper to process the queued requests after a refresh attempt
const processQueue = (error: AxiosError | null, token: string | null = null) => {
  failedQueue.forEach((prom) => {
    if (error) {
      prom.reject(error);
    } else {
      prom.resolve(token);
    }
  });

  failedQueue = [];
};

// ----------------------------------------------------
// Request Interceptor
// ----------------------------------------------------
authClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    // Note: The actual Bearer token injection will happen on the NEXT.js Route Handler Proxy.
    // The browser-side Next.js HTTP Client simply passes along the HttpOnly cookie,
    // which the actual proxy extracts and maps to the external backend.
    return config;
  },
  (error: AxiosError) => {
    return Promise.reject(error);
  }
);

// ----------------------------------------------------
// Response Interceptor
// ----------------------------------------------------
authClient.interceptors.response.use(
  (response) => {
    return response;
  },
  async (error: AxiosError) => {
    const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean };

    // If the error is not 401, or the request was the actual refresh route failing, pass the error along
    if (error.response?.status !== 401 || originalRequest.url?.includes('/api/auth/refresh')) {
      return Promise.reject(error);
    }

    if (originalRequest && !originalRequest._retry) {
      if (isRefreshing) {
        // If a refresh is already in progress, queue this request
        try {
          await new Promise((resolve, reject) => {
            failedQueue.push({ resolve, reject });
          });
          // Once resolved, retry original request
          return authClient(originalRequest);
        } catch (err) {
          return Promise.reject(err);
        }
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        // Ping Next.js Proxy Route to refresh the HttpOnly cookie
        await axios.post(
          '/api/auth/refresh',
          {},
          {
            withCredentials: true, // pass the refresh_token HttpOnly cookie to proxy
            headers: {
              'Content-Type': 'application/json',
            },
          }
        );

        processQueue(null);

        // Retry the original request that failed
        return authClient(originalRequest);

      } catch (refreshError) {
        // If the refresh entirely fails, purge queue and reject
        processQueue(refreshError as AxiosError, null);

        // Redirect to login enforcing global logout
        if (typeof window !== 'undefined') {
          window.location.href = '/login?session_expired=true';
        }
        
        return Promise.reject(refreshError);
      } finally {
        isRefreshing = false;
      }
    }

    return Promise.reject(error);
  }
);

export default authClient;
