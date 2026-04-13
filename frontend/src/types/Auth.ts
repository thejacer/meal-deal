/**
 * Auth-related type definitions.
 */

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  name?: string;
}

export interface TokenPairResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface RefreshTokenRequest {
  refresh_token: string;
}

export interface RegisterResponse {
  user_id: number;
  message: string;
}

export interface LogoutResponse {
  status: string;
  message: string;
}
