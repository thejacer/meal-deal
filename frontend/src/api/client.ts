/**
 * Axios API client instance with authentication interceptors.
 */

import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';
import { TOKEN_TYPE } from '../utils/constants';

const api = axios.create({
  baseURL: '/',
  headers: {
    'Content-Type': 'application/json',
  },
});

/**
 * Request interceptor to add authentication token to outgoing requests.
 */
api.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = localStorage.getItem('access_token');
    if (token && config.headers) {
      config.headers.Authorization = `${TOKEN_TYPE} ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

/**
 * Response interceptor to handle errors and automatically refresh tokens on 401.
 * Only 401 (Unauthorized) triggers a token refresh + possible redirect to login.
 * 500 server errors are passed through as-is so the UI can show a proper message.
 */
api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean };
    const status = error.response?.status;

    // Only handle 401 Unauthorized — not 500 server errors
    if (status === 401 && !originalRequest._retry) {
      originalRequest._retry = true;

      const refreshToken = localStorage.getItem('refresh_token');

      // No refresh token → go to login
      if (!refreshToken) {
        console.log('[Auth Client] No refresh token — redirecting to login');
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
        window.location.href = '/login';
        return Promise.reject(error);
      }

      try {
        console.log('[Auth Client] Attempting token refresh...');
        const response = await axios.post('/auth/refresh', {
          refresh_token: refreshToken,
        });

        const { access_token, refresh_token: new_refresh } = response.data;
        localStorage.setItem('access_token', access_token);
        localStorage.setItem('refresh_token', new_refresh);

        if (originalRequest.headers) {
          originalRequest.headers.Authorization = `${TOKEN_TYPE} ${access_token}`;
        }
        return api(originalRequest);
      } catch (refreshError: any) {
        // Refresh failed (expired / revoked) → go to login
        console.error('[Auth Client] Token refresh failed:', refreshError?.response?.data || refreshError);
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
        window.location.href = '/login';
        return Promise.reject(refreshError);
      }
    }

    // All other errors (400, 403, 404, 500, etc.) — let the caller handle them
    return Promise.reject(error);
  }
);

export default api;
