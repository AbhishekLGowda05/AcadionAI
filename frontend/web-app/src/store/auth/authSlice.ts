import { createAsyncThunk, createSlice } from '@reduxjs/toolkit';
import type { PayloadAction } from '@reduxjs/toolkit';
import {
  changePassword,
  getMe,
  loginUser,
  logoutUser,
  refreshAccessToken,
} from '@/lib/api/auth';
import type { AuthUser, ChangePasswordRequest, LoginRequest, LoginResponse } from '@/lib/api/types';
import axios from 'axios';

interface AuthState {
  user: AuthUser | null;
  accessToken: string | null;
  refreshToken: string | null;
  status: 'idle' | 'loading' | 'succeeded' | 'failed';
  error: string | null;
  isRefreshing: boolean;
}

const clearClientSession = () => {
  if (typeof window === 'undefined') return;
  sessionStorage.removeItem('acadion_refresh_token');
  document.cookie = 'acadion_session=; Max-Age=0; path=/';
};

const initialState: AuthState = {
  user: null,
  accessToken: null,
  refreshToken: typeof window !== 'undefined' ? sessionStorage.getItem('acadion_refresh_token') : null,
  status: 'idle',
  error: null,
  isRefreshing: false,
};

export const fetchMeThunk = createAsyncThunk('auth/fetchMe', async () => getMe());

type LoginThunkError = {
  status?: number;
  message: string;
  fieldErrors?: Record<string, string>;
};

export const loginThunk = createAsyncThunk<LoginResponse, LoginRequest, { rejectValue: LoginThunkError }>(
  'auth/login',
  async (payload, { dispatch, rejectWithValue }) => {
    try {
      const data = await loginUser(payload);
      dispatch(fetchMeThunk());
      return data;
    } catch (error: unknown) {
      if (axios.isAxiosError(error)) {
        const status = error.response?.status;
        const responseData = error.response?.data as {
          message?: string;
          detail?: Array<{ loc: string[]; msg: string }>;
        };
        const fieldErrors: Record<string, string> = {};
        if (status === 422 && Array.isArray(responseData?.detail)) {
          responseData.detail.forEach((d) => {
            const field = d.loc?.[1];
            if (field) fieldErrors[field] = d.msg;
          });
        }
        return rejectWithValue({
          status,
          message: responseData?.message ?? error.message ?? 'Login failed',
          fieldErrors: Object.keys(fieldErrors).length ? fieldErrors : undefined,
        });
      }
      return rejectWithValue({ message: 'Login failed' });
    }
  }
);

export const refreshTokenThunk = createAsyncThunk('auth/refreshToken', async (refreshToken: string) =>
  refreshAccessToken(refreshToken)
);

export const logoutThunk = createAsyncThunk('auth/logout', async (_, { dispatch }) => {
  try {
    await logoutUser();
  } finally {
    dispatch(forceLogout());
  }
});

export const changePasswordThunk = createAsyncThunk<void, ChangePasswordRequest>(
  'auth/changePassword',
  async (payload) => {
    await changePassword(payload);
  }
);

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    setAuthSession(state, action: PayloadAction<{ accessToken: string; refreshToken: string; user: AuthUser }>) {
      state.user = action.payload.user;
      state.accessToken = action.payload.accessToken;
      state.refreshToken = action.payload.refreshToken;
      state.status = 'succeeded';
      state.error = null;
      if (typeof window !== 'undefined') {
        sessionStorage.setItem('acadion_refresh_token', action.payload.refreshToken);
        document.cookie = 'acadion_session=1; path=/; SameSite=Strict; Secure; Max-Age=3600';
      }
    },
    forceLogout(state) {
      state.user = null;
      state.accessToken = null;
      state.refreshToken = null;
      state.status = 'idle';
      state.error = null;
      state.isRefreshing = false;
      clearClientSession();
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(loginThunk.pending, (state) => {
        state.status = 'loading';
        state.error = null;
      })
      .addCase(loginThunk.fulfilled, (state, action: PayloadAction<LoginResponse>) => {
        state.status = 'succeeded';
        state.accessToken = action.payload.access_token;
        state.refreshToken = action.payload.refresh_token;
        if (action.payload.user) {
          state.user = action.payload.user;
        }
        if (typeof window !== 'undefined') {
          sessionStorage.setItem('acadion_refresh_token', action.payload.refresh_token);
          document.cookie = 'acadion_session=1; path=/; SameSite=Strict; Secure; Max-Age=3600';
        }
      })
      .addCase(loginThunk.rejected, (state, action) => {
        state.status = 'failed';
        state.error = action.error.message ?? 'Login failed';
      })
      .addCase(fetchMeThunk.pending, (state) => {
        state.status = 'loading';
      })
      .addCase(fetchMeThunk.fulfilled, (state, action) => {
        state.status = 'succeeded';
        state.user = action.payload;
      })
      .addCase(fetchMeThunk.rejected, (state, action) => {
        state.status = 'failed';
        state.error = action.error.message ?? 'Failed to fetch profile';
      })
      .addCase(refreshTokenThunk.pending, (state) => {
        state.isRefreshing = true;
      })
      .addCase(refreshTokenThunk.fulfilled, (state, action) => {
        state.isRefreshing = false;
        state.accessToken = action.payload.access_token;
        state.refreshToken = action.payload.refresh_token;
        if (typeof window !== 'undefined') {
          sessionStorage.setItem('acadion_refresh_token', action.payload.refresh_token);
        }
      })
      .addCase(refreshTokenThunk.rejected, (state) => {
        state.isRefreshing = false;
      });
  },
});

export const { forceLogout, setAuthSession } = authSlice.actions;
export default authSlice.reducer;
