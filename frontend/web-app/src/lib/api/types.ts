export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in?: number;
  user?: AuthUser;
}

export interface RefreshResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface ForgotPasswordRequest {
  username: string;
  school_id: number;
}

export interface MessageResponse {
  message: string;
}

export interface LoginRequest {
  username: string;
  school_id: number;
  password: string;
}

export interface VerifyOtpResponse {
  reset_token: string;
  expires_in_seconds: number;
}

export interface VerifyOtpRequest {
  username: string;
  school_id: number;
  otp_code: string;
}

export interface ResetPasswordRequest {
  reset_token: string;
  new_password: string;
}

export interface AuthUser {
  user_id: string;
  username: string;
  school_id: number;
  role: string;
  is_active?: boolean;
  first_name?: string;
  last_name?: string;
  phone_number?: string | null;
  profile_picture_url?: string | null;
}

export type UserProfile = AuthUser;

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

export interface CreateUserRequest {
  username: string;
  initial_password: string;
  role_name: 'admin' | 'teacher' | 'accountant';
  first_name?: string;
  last_name?: string;
  phone_number?: string;
  gender?: 'Male' | 'Female' | 'Other' | 'Prefer not to say' | null;
  date_of_birth?: string | null;
}

export interface AdminResetPasswordRequest {
  target_user_id: string;
  new_password: string;
}

export interface BulkImportRequest {
  records: CreateUserRequest[];
}

export interface BulkImportJob {
  job_id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
}

export interface BulkImportStatus {
  job_id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  total: number;
  processed: number;
  succeeded: number;
  failed: number;
  errors: Array<{ row_index: number; reason: string }>;
  school_id: number;
}
