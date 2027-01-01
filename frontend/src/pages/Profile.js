import React, { useEffect, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import { useAuthStore } from '../store/useAuthStore';
import Card from '../components/Card';
import Button from '../components/Button';
import toast from 'react-hot-toast';
import { KeyRound, LogOut, Save } from 'lucide-react';

export default function Profile() {
  const navigate = useNavigate();
  const { user, token, setAuth, logout } = useAuthStore();
  const [form, setForm] = useState({
    full_name: '',
    phone: '',
    date_of_birth: '',
    address: '',
    emergency_contact_name: '',
    emergency_contact_phone: '',
  });
  const [passwords, setPasswords] = useState({
    current_password: '',
    new_password: '',
    confirm_password: '',
  });

  useEffect(() => {
    if (!user) return;
    setForm({
      full_name: user.full_name || '',
      phone: user.phone || '',
      date_of_birth: user.date_of_birth || '',
      address: user.address || '',
      emergency_contact_name: user.emergency_contact_name || '',
      emergency_contact_phone: user.emergency_contact_phone || '',
    });
  }, [user]);

  const updateProfileMutation = useMutation({
    mutationFn: (payload) => api.patch('/api/v1/auth/me', payload),
    onSuccess: (updatedUser) => {
      setAuth(token, updatedUser, false);
      toast.success('Profile updated.');
    },
    onError: (err) => toast.error(err.message || 'Could not update profile.'),
  });

  const changePasswordMutation = useMutation({
    mutationFn: (payload) => api.post('/api/v1/auth/change-password', payload),
    onSuccess: () => {
      toast.success('Password changed. Please sign in again on other devices.');
      setPasswords({ current_password: '', new_password: '', confirm_password: '' });
    },
    onError: (err) => toast.error(err.message || 'Could not change password.'),
  });

  const logoutAllMutation = useMutation({
    mutationFn: () => api.post('/api/v1/auth/logout-all'),
    onSuccess: () => {
      logout();
      toast.success('You have been logged out of all devices.');
      navigate('/login', { replace: true });
    },
    onError: (err) => toast.error(err.message || 'Could not log out of all devices.'),
  });

  const handleProfileSubmit = (e) => {
    e.preventDefault();
    const payload = {};
    if (form.full_name.trim()) payload.full_name = form.full_name.trim();
    if (form.phone.trim()) payload.phone = form.phone.trim();
    if (form.date_of_birth) payload.date_of_birth = form.date_of_birth;
    if (form.address.trim()) payload.address = form.address.trim();
    if (form.emergency_contact_name.trim()) payload.emergency_contact_name = form.emergency_contact_name.trim();
    if (form.emergency_contact_phone.trim()) payload.emergency_contact_phone = form.emergency_contact_phone.trim();
    updateProfileMutation.mutate(payload);
  };

  const handlePasswordSubmit = (e) => {
    e.preventDefault();
    if (passwords.new_password !== passwords.confirm_password) {
      toast.error('New password and confirmation do not match.');
      return;
    }
    changePasswordMutation.mutate({
      current_password: passwords.current_password,
      new_password: passwords.new_password,
    });
  };

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">My Profile</h1>
        <p className="text-sm text-slate-500 mt-1">
          Keep your contact and emergency details up to date before applying for sports memberships.
        </p>
      </div>

      <Card title="Personal & Emergency Details" className="border border-slate-200">
        <form onSubmit={handleProfileSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
              <input
                type="text"
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                required
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Phone (10-digit Indian mobile)</label>
              <input
                type="tel"
                placeholder="9876543210"
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Date of Birth</label>
              <input
                type="date"
                value={form.date_of_birth}
                onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Email</label>
              <input
                type="email"
                value={user?.email || ''}
                disabled
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 text-slate-500 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Residential Address</label>
            <textarea
              rows={2}
              value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Emergency Contact Name</label>
              <input
                type="text"
                value={form.emergency_contact_name}
                onChange={(e) => setForm({ ...form, emergency_contact_name: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Emergency Contact Phone</label>
              <input
                type="tel"
                placeholder="9876543210"
                value={form.emergency_contact_phone}
                onChange={(e) => setForm({ ...form, emergency_contact_phone: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </div>
          </div>

          <div className="flex justify-end">
            <Button type="submit" variant="primary" loading={updateProfileMutation.isPending}>
              <Save className="w-4 h-4 mr-1.5" /> Save Profile
            </Button>
          </div>
        </form>
      </Card>

      <Card title="Change Password" className="border border-slate-200">
        <form onSubmit={handlePasswordSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Current Password</label>
              <input
                type="password"
                required
                value={passwords.current_password}
                onChange={(e) => setPasswords({ ...passwords, current_password: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">New Password (10+ chars)</label>
              <input
                type="password"
                required
                minLength={10}
                value={passwords.new_password}
                onChange={(e) => setPasswords({ ...passwords, new_password: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Confirm New Password</label>
              <input
                type="password"
                required
                minLength={10}
                value={passwords.confirm_password}
                onChange={(e) => setPasswords({ ...passwords, confirm_password: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
          </div>
          <div className="flex justify-end">
            <Button type="submit" variant="secondary" loading={changePasswordMutation.isPending}>
              <KeyRound className="w-4 h-4 mr-1.5" /> Update Password
            </Button>
          </div>
        </form>
      </Card>

      <Card title="Account Security" className="border border-slate-200">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-slate-600">
            End every active session, including this device.
          </p>
          <Button
            type="button"
            variant="danger"
            loading={logoutAllMutation.isPending}
            onClick={() => logoutAllMutation.mutate()}
          >
            <LogOut className="w-4 h-4 mr-1.5" /> Log out of all devices
          </Button>
        </div>
      </Card>
    </div>
  );
}
