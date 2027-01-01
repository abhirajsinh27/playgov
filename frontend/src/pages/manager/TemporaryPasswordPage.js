import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/useAuthStore';
import Button from '../../components/Button';
import Card from '../../components/Card';
import { inputClass } from '../common';

export function TemporaryPasswordPage() {
  const { setAuth } = useAuthStore();
  const navigate = useNavigate();
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const mutation = useMutation({
    mutationFn: (newPassword) => api.post('/api/v1/auth/set-password', { new_password: newPassword }),
    onSuccess: (session) => {
      setAuth(session.access_token, session.user, false);
      toast.success('Password changed. You can now continue.');
      navigate('/manager/today', { replace: true });
    },
    onError: (err) => toast.error(err.message || 'Could not set the new password.'),
  });
  return (
    <div className="mx-auto max-w-lg px-4 py-16">
      <Card title="Set a new password" subtitle="Your temporary password must be replaced before you can use PlayGov." className="border border-slate-200">
        <form onSubmit={(event) => { event.preventDefault(); if (password !== confirmPassword) { toast.error('The passwords do not match.'); return; } mutation.mutate(password); }} className="space-y-4">
          <label className="block text-sm font-medium">New password<input className={`${inputClass} mt-1`} type="password" autoComplete="new-password" minLength={10} required value={password} onChange={(event) => setPassword(event.target.value)} /></label>
          <label className="block text-sm font-medium">Confirm new password<input className={`${inputClass} mt-1`} type="password" autoComplete="new-password" minLength={10} required value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /></label>
          <p className="text-xs text-slate-500">Use at least 10 characters with at least one letter and one number.</p>
          <Button type="submit" className="w-full" loading={mutation.isPending}>Save new password</Button>
        </form>
      </Card>
    </div>
  );
}
