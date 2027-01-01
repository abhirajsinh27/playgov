import React from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { useAuthStore } from '../store/useAuthStore';
import Home from '../pages/Home';
import Login from '../pages/Login';
import Register from '../pages/Register';
import FacilityList from '../pages/FacilityList';
import RegisterSport from '../pages/RegisterSport';
import Attendance from '../pages/Attendance';
import FaceKiosk from '../pages/FaceKiosk';
import ComplexesPage from '../pages/admin/ComplexesPage';
import PrivacyNotice from '../pages/PrivacyNotice';
import MyMemberships from '../pages/MyMemberships';
import Profile from '../pages/Profile';
import Receipt from '../pages/Receipt';
import { AdminCitizensPage } from '../pages/admin/AdminCitizensPage';
import { AdminHolidaysPage } from '../pages/admin/AdminHolidaysPage';
import { AdminManagersPage } from '../pages/admin/AdminManagersPage';
import { AdminAuditPage } from '../pages/admin/AdminAuditPage';
import { AdminOverviewPage } from '../pages/admin/AdminOverviewPage';
import { AdminPeriodReportsPage } from '../pages/admin/AdminPeriodReportsPage';
import { ManagerApplicationsPage } from '../pages/manager/ManagerApplicationsPage';
import { ManagerMembersPage } from '../pages/manager/ManagerMembersPage';
import { ManagerMemberDetailPage } from '../pages/manager/ManagerMemberDetailPage';
import { ManagerRegisterPage } from '../pages/manager/ManagerRegisterPage';
import { ManagerSportsPage } from '../pages/manager/ManagerSportsPage';
import { ManagerTodayPage } from '../pages/manager/ManagerTodayPage';
import { TemporaryPasswordPage } from '../pages/manager/TemporaryPasswordPage';

function AuthLoader() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center gap-3" role="status" aria-live="polite">
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-blue-600 border-t-transparent" />
      <span className="text-sm text-slate-500">Checking your session…</span>
    </div>
  );
}

function AccessDenied({ message = 'You do not have permission to view this page.' }) {
  return (
    <div className="mx-auto max-w-xl px-4 py-20 text-center">
      <h1 className="text-2xl font-bold text-slate-900">Access unavailable</h1>
      <p className="mt-3 text-sm text-slate-600">{message}</p>
    </div>
  );
}

function ProtectedRoute({ children, allowedRoles, assignedComplex = false }) {
  const { authReady, isAuthenticated, role, user } = useAuthStore();
  const location = useLocation();

  if (!authReady) return <AuthLoader />;
  if (!isAuthenticated) return <Navigate to="/login" state={{ from: location }} replace />;
  if (user?.must_change_password && location.pathname !== '/set-password') {
    return <Navigate to="/set-password" replace />;
  }
  if (allowedRoles && !allowedRoles.includes(role)) {
    return <AccessDenied />;
  }
  if (assignedComplex && !user?.facility_id) {
    return <AccessDenied message="You are not assigned to a complex, contact head office." />;
  }
  return children;
}

function PublicOnlyRoute({ children }) {
  const { authReady, isAuthenticated, role, user } = useAuthStore();
  if (!authReady) return <AuthLoader />;
  if (isAuthenticated) {
    if (user?.must_change_password) return <Navigate to="/set-password" replace />;
    const destination = role === 'complex_manager'
      ? '/manager/today'
      : role === 'super_admin'
        ? '/admin/overview'
        : '/attendance';
    return <Navigate to={destination} replace />;
  }
  return children;
}

function RoleRoute({ role, assignedComplex = false, children }) {
  return (
    <ProtectedRoute allowedRoles={[role]} assignedComplex={assignedComplex}>
      {children}
    </ProtectedRoute>
  );
}

function RoleRedirect() {
  const { role } = useAuthStore();
  return <Navigate
    to={role === 'super_admin' ? '/admin/overview' : '/manager/today'}
    replace
  />;
}

function HomeRoute() {
  const { authReady, isAuthenticated, role, user } = useAuthStore();
  if (!authReady) return <AuthLoader />;
  if (isAuthenticated) {
    if (user?.must_change_password) return <Navigate to="/set-password" replace />;
    if (role === 'complex_manager') return <Navigate to="/manager/today" replace />;
    if (role === 'super_admin') return <Navigate to="/admin/overview" replace />;
  }
  return <Home />;
}

export default function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<HomeRoute />} />
      <Route path="/facilities" element={<FacilityList />} />
      <Route path="/privacy" element={<PrivacyNotice />} />
      <Route path="/login" element={<PublicOnlyRoute><Login /></PublicOnlyRoute>} />
      <Route path="/register" element={<PublicOnlyRoute><Register /></PublicOnlyRoute>} />

      <Route path="/register-sport" element={<RoleRoute role="citizen"><RegisterSport /></RoleRoute>} />
      <Route path="/attendance" element={<RoleRoute role="citizen"><Attendance /></RoleRoute>} />
      <Route path="/memberships" element={<RoleRoute role="citizen"><MyMemberships /></RoleRoute>} />
      <Route
        path="/profile"
        element={
          <ProtectedRoute allowedRoles={['citizen', 'complex_manager', 'super_admin']}>
            <Profile />
          </ProtectedRoute>
        }
      />
      <Route
        path="/receipt/:registrationId"
        element={
          <ProtectedRoute allowedRoles={['citizen', 'complex_manager', 'super_admin']}>
            <Receipt />
          </ProtectedRoute>
        }
      />
      <Route
        path="/set-password"
        element={
          <ProtectedRoute allowedRoles={['complex_manager']}>
            <TemporaryPasswordPage />
          </ProtectedRoute>
        }
      />

      <Route path="/manager/today" element={<RoleRoute role="complex_manager" assignedComplex><ManagerTodayPage /></RoleRoute>} />
      <Route path="/manager/applications" element={<RoleRoute role="complex_manager" assignedComplex><ManagerApplicationsPage /></RoleRoute>} />
      <Route path="/manager/members" element={<RoleRoute role="complex_manager" assignedComplex><ManagerMembersPage /></RoleRoute>} />
      <Route path="/manager/members/:userId" element={<RoleRoute role="complex_manager" assignedComplex><ManagerMemberDetailPage /></RoleRoute>} />
      <Route path="/manager/register" element={<RoleRoute role="complex_manager" assignedComplex><ManagerRegisterPage /></RoleRoute>} />
      <Route path="/manager/sports" element={<RoleRoute role="complex_manager" assignedComplex><ManagerSportsPage /></RoleRoute>} />
      <Route path="/attendance-kiosk" element={<RoleRoute role="complex_manager" assignedComplex><FaceKiosk /></RoleRoute>} />

      <Route path="/admin/overview" element={<RoleRoute role="super_admin"><AdminOverviewPage /></RoleRoute>} />
      <Route path="/admin/complexes" element={<RoleRoute role="super_admin"><ComplexesPage /></RoleRoute>} />
      <Route path="/admin/managers" element={<RoleRoute role="super_admin"><AdminManagersPage /></RoleRoute>} />
      <Route path="/admin/citizens" element={<RoleRoute role="super_admin"><AdminCitizensPage /></RoleRoute>} />
      <Route path="/admin/reports" element={<RoleRoute role="super_admin"><AdminPeriodReportsPage /></RoleRoute>} />
      <Route path="/admin/holidays" element={<RoleRoute role="super_admin"><AdminHolidaysPage /></RoleRoute>} />
      <Route path="/admin/audit" element={<RoleRoute role="super_admin"><AdminAuditPage /></RoleRoute>} />

      <Route
        path="/admin"
        element={
          <ProtectedRoute allowedRoles={['complex_manager', 'super_admin']}>
            <RoleRedirect />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
