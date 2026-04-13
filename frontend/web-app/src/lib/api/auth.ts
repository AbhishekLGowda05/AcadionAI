import apiClient from './client';
import {
  LoginRequest,
  LoginResponse,
  RefreshResponse,
  ForgotPasswordRequest,
  MessageResponse,
  VerifyOtpRequest,
  VerifyOtpResponse,
  ResetPasswordRequest,
  UserProfile,
  ChangePasswordRequest,
  AdminResetPasswordRequest,
  CreateUserRequest,
  BulkImportRequest,
  BulkImportJob,
  BulkImportStatus,
} from './types';

export async function loginUser(payload: LoginRequest): Promise<LoginResponse> {
  const response = await apiClient.post<
    | LoginResponse
    | {
        token: LoginResponse;
        user: UserProfile;
      }
  >('/auth/login', payload);
  const data = response.data;
  if ('token' in data) {
    return {
      ...data.token,
      user: data.user,
    };
  }
  return data;
}

export async function refreshAccessToken(token: string): Promise<RefreshResponse> {
  const response = await apiClient.post<RefreshResponse>('/auth/refresh', { refresh_token: token });
  return response.data;
}

export async function forgotPassword(payload: ForgotPasswordRequest): Promise<MessageResponse> {
  const response = await apiClient.post<MessageResponse>('/auth/forgot-password', payload);
  return response.data;
}

export async function verifyOtp(payload: VerifyOtpRequest): Promise<VerifyOtpResponse> {
  const response = await apiClient.post<VerifyOtpResponse>('/auth/verify-otp', payload);
  return response.data;
}

export async function resetPassword(payload: ResetPasswordRequest): Promise<void> {
  await apiClient.post('/auth/reset-password', payload);
}

export async function logoutUser(): Promise<void> {
  await apiClient.post('/auth/logout');
}

export async function getMe(): Promise<UserProfile> {
  const response = await apiClient.get<UserProfile>('/auth/me');
  return response.data;
}

export async function changePassword(payload: ChangePasswordRequest): Promise<void> {
  await apiClient.post('/auth/change-password', payload);
}

export async function adminResetPassword(payload: AdminResetPasswordRequest): Promise<void> {
  await apiClient.post('/auth/admin/reset-password', payload);
}

export async function adminCreateUser(payload: CreateUserRequest): Promise<UserProfile> {
  const response = await apiClient.post<UserProfile>('/auth/admin/users', payload);
  return response.data;
}

export async function adminBulkImport(payload: BulkImportRequest): Promise<BulkImportJob> {
  const response = await apiClient.post<BulkImportJob>('/auth/admin/users/bulk-import', payload);
  return response.data;
}

export async function adminPollBulkImport(jobId: string): Promise<BulkImportStatus> {
  const response = await apiClient.get<BulkImportStatus>(`/auth/admin/users/bulk-import/${jobId}`);
  return response.data;
}
