import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  BarChart3,
  Building2,
  CalendarCheck,
  Camera,
  ClipboardList,
  FileText,
  LogOut,
  Menu,
  ShieldCheck,
  Trophy,
  UserCheck,
  Users,
  X,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { api } from '../services/api';
import { useAuthStore } from '../store/useAuthStore';
import Avatar from './Avatar';
import Button from './Button';

const linksByRole = {
  citizen: [
    { to: '/facilities', label: 'Complexes', Icon: Building2 },
    { to: '/register-sport', label: 'Join Sport', Icon: FileText },
    { to: '/memberships', label: 'Memberships', Icon: UserCheck },
    { to: '/attendance', label: 'Attendance', Icon: CalendarCheck },
  ],
  complex_manager: [
    { to: '/manager/today', label: 'Today', Icon: CalendarCheck },
    { to: '/manager/applications', label: 'Applications', Icon: ClipboardList },
    { to: '/manager/members', label: 'Members', Icon: Users },
    { to: '/manager/register', label: 'Register', Icon: BarChart3 },
    { to: '/manager/sports', label: 'Sports & Fees', Icon: Building2 },
    { to: '/attendance-kiosk', label: 'Entry Kiosk', Icon: Camera },
  ],
  super_admin: [
    { to: '/admin/overview', label: 'Overview', Icon: BarChart3 },
    { to: '/admin/complexes', label: 'Complexes', Icon: Building2 },
    { to: '/admin/managers', label: 'Managers', Icon: Users },
    { to: '/admin/citizens', label: 'Citizens', Icon: UserCheck },
    { to: '/admin/reports', label: 'Reports', Icon: ClipboardList },
    { to: '/admin/holidays', label: 'Holidays', Icon: CalendarCheck },
    { to: '/admin/audit', label: 'Audit', Icon: ShieldCheck },
  ],
};

export default function Navbar() {
  const { user, isAuthenticated, role, logout } = useAuthStore();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const { data: assignedComplexes = [] } = useQuery({
    queryKey: ['manager-header-complex', user?.facility_id],
    queryFn: () => api.get('/api/v1/facilities/'),
    enabled: isAuthenticated && role === 'complex_manager' && Boolean(user?.facility_id),
    staleTime: 5 * 60 * 1000,
  });
  const complexName = assignedComplexes[0]?.name;
  const links = isAuthenticated ? (linksByRole[role] || []) : [];

  const handleLogout = async () => {
    try {
      await api.post('/api/v1/auth/logout', undefined, {
        headers: { 'X-Requested-With': 'playgov' },
      });
    } catch {
      toast.error('The server session could not be revoked; this device will still be signed out.');
    }
    logout();
    toast.success('Logged out successfully');
    navigate('/login');
  };

  const linkClass = (to) => (
    `flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl px-2.5 py-2 text-xs font-semibold transition ${
      location.pathname === to || location.pathname.startsWith(`${to}/`)
        ? 'bg-blue-50 text-blue-700'
        : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
    }`
  );

  const homePath = isAuthenticated
    ? role === 'complex_manager'
      ? '/manager/today'
      : role === 'super_admin'
        ? '/admin/overview'
        : '/'
    : '/';

  const roleLabel = role === 'super_admin'
    ? 'Super Admin'
    : role === 'complex_manager'
      ? 'Complex Manager'
      : 'Citizen';

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur-md">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex min-h-16 items-center justify-between gap-3">
          <Link to={homePath} className="flex shrink-0 items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-white shadow-md">
              <Trophy className="h-5 w-5" />
            </div>
            <div>
              <span className="block text-lg font-bold leading-none tracking-tight text-slate-900">
                Play<span className="text-blue-600">Gov</span>
              </span>
              <span className="block text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Gujarat Sports Portal
              </span>
            </div>
          </Link>

          <nav className="hidden min-w-0 flex-1 items-center justify-center gap-1 overflow-x-auto lg:flex">
            {links.map(({ to, label, Icon }) => (
              <Link key={to} to={to} className={linkClass(to)}>
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </Link>
            ))}
          </nav>

          <div className="hidden shrink-0 items-center gap-3 md:flex">
            {isAuthenticated ? (
              <>
                <Link to="/profile" className="flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5">
                  <Avatar name={user?.full_name || user?.email} size="sm" />
                  <span className="text-left text-xs">
                    <span className="block max-w-36 truncate font-semibold text-slate-800">
                      {user?.full_name || user?.email}
                    </span>
                    <span className="block max-w-44 truncate text-[10px] font-bold uppercase tracking-wider text-slate-500">
                      {roleLabel}{role === 'complex_manager' && complexName ? ` · ${complexName}` : ''}
                    </span>
                  </span>
                </Link>
                <Button variant="ghost" size="sm" onClick={handleLogout} title="Sign out">
                  <LogOut className="h-4 w-4" />
                </Button>
              </>
            ) : (
              <div className="flex items-center gap-2">
                <Link to="/facilities" className={linkClass('/facilities')}>Complexes & Sports</Link>
                <Link to="/login"><Button variant="ghost" size="sm">Log in</Button></Link>
                <Link to="/register"><Button variant="primary" size="sm">Sign up</Button></Link>
              </div>
            )}
          </div>

          <button
            type="button"
            className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
            aria-label={mobileMenuOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((open) => !open)}
          >
            {mobileMenuOpen ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
          </button>
        </div>
      </div>

      {mobileMenuOpen && (
        <div className="border-t border-slate-200 bg-white px-4 py-3 lg:hidden">
          <nav className="space-y-1">
            {!isAuthenticated && (
              <Link to="/facilities" onClick={() => setMobileMenuOpen(false)} className={linkClass('/facilities')}>
                <Building2 className="h-4 w-4" /> Complexes & Sports
              </Link>
            )}
            {links.map(({ to, label, Icon }) => (
              <Link key={to} to={to} onClick={() => setMobileMenuOpen(false)} className={linkClass(to)}>
                <Icon className="h-4 w-4" />
                {label}
              </Link>
            ))}
          </nav>
          <div className="mt-3 border-t border-slate-100 pt-3">
            {isAuthenticated ? (
              <div className="flex items-center justify-between gap-3">
                <Link to="/profile" onClick={() => setMobileMenuOpen(false)} className="flex min-w-0 items-center gap-2">
                  <Avatar name={user?.full_name || user?.email} size="sm" />
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium text-slate-800">{user?.full_name || user?.email}</span>
                    <span className="block truncate text-xs text-slate-500">
                      {roleLabel}{role === 'complex_manager' && complexName ? ` · ${complexName}` : ''}
                    </span>
                  </span>
                </Link>
                <Button variant="danger" size="sm" onClick={handleLogout}>Log out</Button>
              </div>
            ) : (
              <div className="flex gap-2">
                <Link to="/login" className="flex-1" onClick={() => setMobileMenuOpen(false)}>
                  <Button variant="secondary" className="w-full">Log in</Button>
                </Link>
                <Link to="/register" className="flex-1" onClick={() => setMobileMenuOpen(false)}>
                  <Button variant="primary" className="w-full">Sign up</Button>
                </Link>
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
