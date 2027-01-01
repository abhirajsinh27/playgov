import React, { useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import Navbar from './components/Navbar';
import IdleTimeout from './components/IdleTimeout';
import AppRoutes from './routes/AppRoutes';
import { Trophy, Heart } from 'lucide-react';
import toast from 'react-hot-toast';
import { refreshAuthSession } from './services/api';
import { useAuthStore } from './store/useAuthStore';

export default function App() {
  const navigate = useNavigate();
  const { setAuth, setAuthReady, logout } = useAuthStore();

  useEffect(() => {
    let active = true;
    const restoreSession = () => {
      refreshAuthSession()
        .then((session) => {
          if (active) setAuth(session.access_token, session.user, false);
        })
        .catch(() => {
          if (active) logout(false);
        })
        .finally(() => {
          if (active) setAuthReady(true);
        });
    };
    const handleExpired = () => {
      toast.error('Session expired');
      navigate('/login', { replace: true });
    };
    window.addEventListener('playgov:auth-sync', restoreSession);
    window.addEventListener('playgov:session-expired', handleExpired);
    restoreSession();
    return () => {
      active = false;
      window.removeEventListener('playgov:auth-sync', restoreSession);
      window.removeEventListener('playgov:session-expired', handleExpired);
    };
  }, [logout, navigate, setAuth, setAuthReady]);

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-800">
      {/* Global Notifications */}
      <Toaster
        position="top-right"
        toastOptions={{
          duration: 4000,
          style: {
            background: '#ffffff',
            color: '#1e293b',
            borderRadius: '16px',
            border: '1px solid #e2e8f0',
            boxShadow: '0 10px 25px -5px rgba(0, 0, 0, 0.05), 0 8px 10px -6px rgba(0, 0, 0, 0.05)',
            fontSize: '13px',
            padding: '12px 16px',
          },
        }}
      />

      {/* Header */}
      <Navbar />

      {/* Page Content */}
      <main className="flex-1">
        <IdleTimeout />
        <AppRoutes />
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-200 bg-white py-8 text-xs text-slate-500">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded-lg bg-blue-600 text-white flex items-center justify-center">
              <Trophy className="w-3.5 h-3.5" />
            </div>
            <span className="font-semibold text-slate-700">
              PlayGov — Ahmedabad Municipal Corporation Sports Authority
            </span>
          </div>

          <p className="flex items-center gap-1">
            Empowering citizens across Gujarat with digital sports and fitness access
          </p>

          <div className="flex items-center gap-4">
            <Link to="/privacy" className="hover:text-blue-700 underline">Privacy</Link>
            <p>© {new Date().getFullYear()} PlayGov. All rights reserved.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
