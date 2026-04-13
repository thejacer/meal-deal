import React, { useState } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';
import Button from '../../components/ui/Button';
import Input from '../../components/ui/Input';

export function LoginPage() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const from = (location.state as any)?.from?.pathname || '/dashboard';

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsLoading(true);

    console.log('[LoginPage] Login attempt', { email, fromPath: from });
    console.log('[LoginPage] Current localStorage tokens:', {
      access_token: !!localStorage.getItem('access_token'),
      refresh_token: !!localStorage.getItem('refresh_token')
    });

    try {
      await login(email, password);
      console.log('[LoginPage] Login succeeded');
      console.log('[LoginPage] New localStorage tokens:', {
        access_token: !!localStorage.getItem('access_token'),
        refresh_token: !!localStorage.getItem('refresh_token')
      });
      
      // Check AuthContext state after login
      const storedTokens = {
        access_token: localStorage.getItem('access_token'),
        refresh_token: localStorage.getItem('refresh_token')
      };
      console.log('[LoginPage] About to navigate to:', from, 'with tokens:', !!storedTokens.access_token);
      
      // Direct navigation without delay - the context state should already be updated
      navigate(from, { replace: true });
    } catch (err: any) {
      setIsLoading(false);
      const errorMsg = err.message || 'Login failed. Please try again.';
      setError(errorMsg);
      console.error('[LoginPage] Login failed:', errorMsg);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-pink-50 to-amber-50 px-4">
      <div className="max-w-md w-full space-y-8 bg-white p-8 rounded-xl shadow-lg">
        <div className="text-center">
          <h1 className="text-3xl font-bold text-gray-900">Welcome Back</h1>
          <p className="mt-2 text-sm text-gray-600">Sign in to your Meal Deal account</p>
        </div>

        <form onSubmit={handleSubmit} className="mt-8 space-y-6">
          {error && (
            <div className="bg-red-50 border-l-4 border-red-500 p-4 rounded">
              <p className="text-sm text-red-700">{error}</p>
            </div>
          )}

          <div className="space-y-4">
            <Input
              type="email"
              label="Email address"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            
            <Input
              type="password"
              label="Password"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <Button 
            type="submit" 
            className="w-full" 
            isLoading={isLoading}
            disabled={!email || !password}
          >
            Sign in
          </Button>

          <p className="text-center text-sm text-gray-600">
            Don't have an account?{' '}
            <Link to="/register" className="font-medium text-pink-600 hover:text-pink-500">
              Sign up free
            </Link>
          </p>
        </form>

        {/* Demo credentials help */}
        <div className="mt-6 p-4 bg-blue-50 rounded-lg border border-blue-200">
          <p className="text-xs text-blue-800 font-medium mb-1">Demo Account:</p>
          <code className="text-xs bg-white px-2 py-1 rounded block mb-1">
            Email: demo@example.com
          </code>
          <code className="text-xs bg-white px-2 py-1 rounded">
            Password: DemoPass123!
          </code>
        </div>
      </div>
    </div>
  );
}

export default LoginPage;
