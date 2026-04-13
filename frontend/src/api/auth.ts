/**
 * Authentication API service.
 */

import api from './client';
import {
  LoginRequest,
  RegisterRequest,
  TokenPairResponse,
  RefreshTokenRequest,
  RegisterResponse,
  LogoutResponse,
} from '../types/Auth';

/**
 * Authentication service for managing user login, registration, and token management.
 */
export const authService = {
  /**
   * Authenticate a user with email and password.
   * @param data - Login credentials containing email and password.
   * @returns Token pair response with access and refresh tokens.
   */
  async login(data: LoginRequest): Promise<TokenPairResponse> {
    const response = await api.post<TokenPairResponse>('/auth/login', data);
    return response.data;
  },

  /**
   * Register a new user.
   * @param data - Registration request with email, password, and optional name.
   * @returns Register response with the new user ID and message.
   */
  async register(data: RegisterRequest): Promise<RegisterResponse> {
    const response = await api.post<RegisterResponse>('/auth/register', data);
    return response.data;
  },

  /**
   * Refresh authentication tokens.
   * @param refreshTokenData - Request containing the refresh token.
   * @returns New token pair with updated access and refresh tokens.
   */
  async refresh(refreshTokenData: RefreshTokenRequest): Promise<TokenPairResponse> {
    const response = await api.post<TokenPairResponse>('/auth/refresh', refreshTokenData, {
      // Don't add auth header for this call - it's handled specially
      headers: { Authorization: undefined },
    });
    return response.data;
  },

  /**
   * Logout a user and invalidate their refresh token.
   * @param refreshTokenData - Request containing the refresh token to invalidate.
   * @returns Logout response with status and message.
   */
  async logout(refreshTokenData: RefreshTokenRequest): Promise<LogoutResponse> {
    const response = await api.post<LogoutResponse>('/auth/logout', refreshTokenData);
    return response.data;
  },

  /**
   * Get current authenticated user's information.
   * @returns Current user data (implement when backend user profile endpoint is ready).
   */
  async getMe(): Promise<any> {
    // Implement when backend user profile endpoint is ready
    return api.get('/auth/me');
  },
};
