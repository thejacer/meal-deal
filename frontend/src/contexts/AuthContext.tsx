import React, { createContext, useContext, useReducer, useEffect, useCallback, useRef } from 'react';
import { authService } from '../api/auth';
import { AuthUser } from '../types/User';
import { TokenPairResponse } from '../types/Auth';
import { REFRESH_TOKEN_KEY, ACCESS_TOKEN_KEY } from '../utils/constants';

interface AuthState {
  user: AuthUser | null;
  isLoggedIn: boolean;
  isLoading: boolean;
  error: string | null;
}

type AuthAction =
  | { type: 'LOGIN_START' }
  | { type: 'LOGIN_SUCCESS'; payload: AuthUser }
  | { type: 'LOGIN_FAILURE'; payload: string }
  | { type: 'LOGOUT' }
  | { type: 'CHECK_AUTH_SUCCESS'; payload: boolean };

const initialState: AuthState = {
  user: null,
  isLoggedIn: false,
  isLoading: true,
  error: null,
};

function authReducer(state: AuthState, action: AuthAction): AuthState {
  switch (action.type) {
    case 'LOGIN_START':
      return { ...state, isLoading: true, error: null };
    case 'LOGIN_SUCCESS':
      return {
        ...state,
        user: action.payload,
        isLoggedIn: true,
        isLoading: false,
        error: null,
      };
    case 'LOGIN_FAILURE':
      return { ...state, isLoading: false, error: action.payload };
    case 'LOGOUT':
      localStorage.removeItem(ACCESS_TOKEN_KEY);
      localStorage.removeItem(REFRESH_TOKEN_KEY);
      return { ...initialState, isLoading: false };
    case 'CHECK_AUTH_SUCCESS':
      return {
        ...state,
        isLoggedIn: action.payload,
        isLoading: false,
        user: action.payload ? state.user : null,
      };
    default:
      return state;
  }
}

interface RegisterData {
  email: string;
  password: string;
  name?: string;
}

interface AuthContextType extends AuthState {
  login: (email: string, password: string) => Promise<void>;
  register: (data: RegisterData) => Promise<string>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state, dispatch] = useReducer(authReducer, initialState);
  const hasProcessedMountRef = useRef<boolean>(false);

  // On mount: IMMEDIATELY check localStorage - show logged in state if tokens exist
    useEffect(() => {
      if (hasProcessedMountRef.current) return; // Prevent double processing
      hasProcessedMountRef.current = true;

      console.log('[AuthContext] Mount check - checking tokens...');
      
      const accessToken = localStorage.getItem(ACCESS_TOKEN_KEY);
      const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);

      if (accessToken && refreshToken) {
        // TOKENS EXIST - IMMEDIATELY show as logged in (prevent flash)
        console.log('[AuthContext] Tokens found, assuming logged in');
        
        dispatch({ type: 'LOGIN_SUCCESS', payload: {
          id: 0,
          email: 'Unknown', // Placeholder until validation complete
          is_active: true,
          access_token: accessToken,
          refresh_token: refreshToken,
        }});
        
        // Silently validate in background
        authService.getMe().then((response) => {
          const data = response.data ?? response;
          console.log('[AuthContext] Token validation confirmed:', data);
          dispatch({ type: 'LOGIN_SUCCESS', payload: {
            id: data.id ?? 0,
            email: data.email ?? '',
            is_active: true,
            access_token: accessToken,
            refresh_token: refreshToken,
          }});
        }).catch((err) => {
          console.error('[AuthContext] Token validation failed:', err);
          // Don't change state - let axios interceptor handle it if needed
        });
      } else {
        // No tokens - ensure not logged in
        console.log('[AuthContext] No tokens found, staying logged out');
        dispatch({ type: 'CHECK_AUTH_SUCCESS', payload: false });
      }
    }, []);

const login = useCallback(async (email: string, password: string) => {
    console.log('[AuthContext] Login attempt for:', email);
    dispatch({ type: 'LOGIN_START' });
    
    try {
      const response: TokenPairResponse = await authService.login({ email, password });

      console.log('[AuthContext] Login successful, storing tokens...');
      localStorage.setItem(ACCESS_TOKEN_KEY, response.access_token);
      localStorage.setItem(REFRESH_TOKEN_KEY, response.refresh_token);

      // Fetch real user profile after login
      let userId = 0;
      try {
        const meResponse = await authService.getMe();
        const meData = meResponse.data ?? meResponse;
        userId = meData.id ?? 0;
        console.log('[AuthContext] User profile fetched, ID:', userId);
      } catch (meError) {
        // Non-fatal — we still have email from login
        console.warn('[AuthContext] Failed to fetch user profile after login:', meError);
      }

      const authUser: AuthUser = {
        id: userId,
        email: email,
        is_active: true,
        access_token: response.access_token,
        refresh_token: response.refresh_token,
      };

      console.log('[AuthContext] Dispatching LOGIN_SUCCESS', authUser);
      dispatch({ type: 'LOGIN_SUCCESS', payload: authUser });
    } catch (error: any) {
      const errorMessage = error.response?.data?.detail || 'Login failed';
      console.error('[AuthContext] Login failed:', errorMessage, error);
      dispatch({ type: 'LOGIN_FAILURE', payload: errorMessage });
      throw error;
    }
  }, []);

  const register = useCallback(async (data: RegisterData): Promise<string> => {
    try {
      const response = await authService.register(data);
      return response.message;
    } catch (error: any) {
      const errorMessage = error.response?.data?.detail || 'Registration failed';
      throw new Error(errorMessage);
    }
  }, []);

  const logout = useCallback(() => {
    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
    if (refreshToken) {
      authService.logout({ refresh_token: refreshToken }).catch(() => {
        // Ignore errors — still clear tokens
      });
    }
    dispatch({ type: 'LOGOUT' });
  }, []);

  return (
    <AuthContext.Provider value={{ ...state, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}

export default AuthContext;
