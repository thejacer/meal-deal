import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from './AuthContext';

interface ProtectedRouteProps {
  children: React.ReactNode;
}

export function AuthProtectedRoute({ children }: ProtectedRouteProps) {
  const { isLoggedIn, isLoading } = useAuth();
  const location = useLocation();

  console.log('[AuthProtectedRoute] Checking auth - loading:', isLoading, 'logged in:', isLoggedIn);

  if (isLoading) {
    console.log('[AuthProtectedRoute] Showing loading spinner');
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="animate-spin rounded-full h-16 w-16 border-t-4 border-b-4 border-pink-500"></div>
      </div>
    );
  }

  if (!isLoggedIn) {
    console.log('[AuthProtectedRoute] Not logged in, redirecting to /login');
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  console.log('[AuthProtectedRoute] User authenticated, rendering children');
  return <>{children}</>;
}

export default AuthProtectedRoute;
