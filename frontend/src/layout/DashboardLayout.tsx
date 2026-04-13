import { useState } from 'react';
import { Outlet, Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import {
  Utensils,
  Heart,
  Share2,
  Brain,
  Settings,
  LogOut,
  Menu,
  X,
  ShoppingCart,
  CalendarClock,
  CalendarDays,
} from 'lucide-react';

const navigation = [
  { name: 'Meals',        href: '/dashboard/meals',        icon: Utensils      },
  { name: 'Favorites',    href: '/dashboard/favorites',    icon: Heart         },
  { name: 'Shared',       href: '/dashboard/sharing',      icon: Share2        },
  { name: 'AI Planner',   href: '/dashboard/ai-planner',   icon: Brain         },
  { name: 'Calendar',     href: '/dashboard/calendar',     icon: CalendarDays  },
  { name: 'Schedule',     href: '/dashboard/schedule',     icon: CalendarClock },
  { name: 'Ingredients',  href: '/dashboard/ingredients',  icon: ShoppingCart  },
  { name: 'AI Settings',  href: '/dashboard/ai-settings',  icon: Settings      },
];

export function DashboardLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Mobile menu button */}
      <div className="lg:hidden flex items-center justify-between p-4 bg-white border-b">
        <h1 className="text-xl font-bold text-pink-600">Meal Deal</h1>
        <button onClick={() => setSidebarOpen(true)} className="p-2 rounded-md hover:bg-gray-100">
          <Menu className="w-6 h-6" />
        </button>
      </div>

      {/* Sidebar - Desktop */}
      <aside className="hidden lg:fixed lg:inset-y-0 lg:flex lg:flex-col lg:w-64 lg:bg-white lg:border-r">
        <div className="flex items-center gap-2 px-6 py-5 border-b">
          <Utensils className="w-8 h-8 text-pink-600" />
          <span className="text-xl font-bold text-gray-900">Meal Deal</span>
        </div>

        <nav className="flex-1 px-4 py-6 space-y-1">
          {navigation.map((item) => {
            const isActive = location.pathname.includes(item.href);
            return (
              <Link
                key={item.name}
                to={item.href}
                className={`flex items-center gap-3 px-4 py-3 text-sm font-medium rounded-lg transition-colors ${
                  isActive
                    ? 'bg-pink-50 text-pink-700'
                    : 'text-gray-700 hover:bg-gray-100'
                }`}
              >
                <item.icon className="w-5 h-5" />
                {item.name}
              </Link>
            );
          })}
        </nav>

        {/* User profile & logout */}
        <div className="p-4 border-t">
          <div className="flex items-center gap-3 px-3 py-2 mb-2">
            <div className="w-10 h-10 bg-pink-100 rounded-full flex items-center justify-center">
              <span className="text-lg font-semibold text-pink-600">
                {user?.email ? user.email[0]?.toUpperCase() || 'U' : 'U'}
              </span>
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-900 truncate">{user?.email}</p>
            </div>
          </div>
          
          <button
            onClick={handleLogout}
            className="w-full flex items-center gap-3 px-4 py-2 text-sm text-gray-700 hover:bg-gray-100 rounded-lg transition-colors"
          >
            <LogOut className="w-5 h-5" />
            Logout
          </button>
        </div>
      </aside>

      {/* Mobile sidebar overlay */}
      {sidebarOpen && (
        <>
          <div 
            className="fixed inset-0 bg-black bg-opacity-50 z-40 lg:hidden"
            onClick={() => setSidebarOpen(false)}
          />
          <div className="fixed inset-y-0 left-0 w-64 bg-white z-50 lg:hidden">
            <div className="flex items-center justify-between p-4 border-b">
              <span className="text-xl font-bold text-pink-600">Meal Deal</span>
              <button onClick={() => setSidebarOpen(false)}>
                <X className="w-6 h-6" />
              </button>
            </div>
            
            <nav className="px-4 py-6 space-y-1">
              {navigation.map((item) => {
                const isActive = location.pathname.includes(item.href);
                return (
                  <Link
                    key={item.name}
                    to={item.href}
                    onClick={() => setSidebarOpen(false)}
                    className={`flex items-center gap-3 px-4 py-3 text-sm font-medium rounded-lg ${
                      isActive 
                        ? 'bg-pink-50 text-pink-700'
                        : 'text-gray-700 hover:bg-gray-100'
                    }`}
                  >
                    <item.icon className="w-5 h-5" />
                    {item.name}
                  </Link>
                );
              })}
            </nav>

            {/* Mobile logout */}
            <div className="absolute bottom-0 left-0 right-0 p-4 border-t">
              <button
                onClick={handleLogout}
                className="w-full flex items-center gap-3 px-4 py-2 text-sm text-gray-700 hover:bg-gray-100 rounded-lg"
              >
                <LogOut className="w-5 h-5" />
                Logout
              </button>
            </div>
          </div>
        </>
      )}

      {/* Main content area */}
      <main className="lg:pl-64">
        <Outlet />
      </main>
    </div>
  );
}

export default DashboardLayout;
