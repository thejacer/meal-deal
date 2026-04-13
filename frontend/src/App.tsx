import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './contexts/AuthContext';
import { AuthProtectedRoute } from './contexts/AuthProtectedRoute';
import { LoginPage } from './pages/auth/LoginPage';
import { RegisterPage } from './pages/auth/RegisterPage';
import { DashboardLayout } from './layout/DashboardLayout';
import { MealsPage } from './pages/MealsPage';
import { FavoritesPage } from './pages/FavoritesPage';
import { SharedMealsPage } from './pages/SharedMealsPage';
import { AIMealPlannerPage } from './pages/AIMealPlanner';
import { AISettingsPage } from './pages/AISettingsPage';
import { IngredientsPage } from './pages/IngredientsPage';
import { SchedulePage } from './pages/SchedulePage';
import { MonthCalendarPage } from './pages/MonthCalendarPage';

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          {/* Public routes */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          
          {/* Protected routes */}
          <Route 
            path="/dashboard/*" 
            element={
              <AuthProtectedRoute>
                <DashboardLayout />
              </AuthProtectedRoute>
            }
          >
            <Route index element={<Navigate to="meals" replace />} />
            <Route path="meals" element={<MealsPage />} />
            <Route path="favorites" element={<FavoritesPage />} />
            <Route path="sharing" element={<SharedMealsPage />} />
            <Route path="ai-planner" element={<AIMealPlannerPage />} />
            <Route path="ai-settings" element={<AISettingsPage />} />
            <Route path="ingredients" element={<IngredientsPage />} />
            <Route path="schedule" element={<SchedulePage />} />
            <Route path="calendar" element={<MonthCalendarPage />} />
          </Route>
          
          {/* Default redirect */}
          <Route path="/" element={<Navigate to="/dashboard/meals" replace />} />
          
          {/* 404 */}
          <Route path="*" element={<div className="min-h-screen flex items-center justify-center"><h1 className="text-2xl">Page not found</h1></div>} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
