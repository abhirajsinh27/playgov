import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import AttendanceCalendar from '../components/AttendanceCalendar';
import Card from '../components/Card';
import Button from '../components/Button';
import toast from 'react-hot-toast';
import {
  AlertCircle,
  ArrowRight,
  Bell,
  ShieldCheck,
} from 'lucide-react';

const parseApiDate = (value) => new Date(
  typeof value === 'string' && !/[zZ]|[+-]\d{2}:\d{2}$/.test(value)
    ? `${value}Z`
    : value
);

export default function Attendance() {
  const queryClient = useQueryClient();
  const { data: registrations = [], isLoading: loadingRegs } = useQuery({
    queryKey: ['my-registrations'],
    queryFn: () => api.get('/api/v1/registrations/my')
  });
  const { data: notices = [] } = useQuery({
    queryKey: ['my-notices'],
    queryFn: () => api.get('/api/v1/registrations/my/notices'),
  });
  const { data: faceEnrollment = { enrolled: false, needs_reenrollment: false } } = useQuery({
    queryKey: ['face-enrollment'],
    queryFn: () => api.get('/api/v1/attendance/face/status')
  });
  const deleteFaceReferenceMutation = useMutation({
    mutationFn: () => api.delete('/api/v1/attendance/face/reference'),
    onSuccess: () => {
      toast.success('Face enrollment and consent removed.');
      queryClient.invalidateQueries(['face-enrollment']);
    },
    onError: (error) => toast.error(error.message || 'Face enrollment could not be removed')
  });

  const [dismissedExpiryNotices, setDismissedExpiryNotices] = useState({});
  const [selectedRegId, setSelectedRegId] = useState(null);
  const now = Date.now();

  const paidRegistrations = registrations.filter(
    (registration) =>
      registration.status === 'approved' &&
      registration.payment_status === 'paid' &&
      registration.membership_expires_at
  );
  const activeRegistrations = paidRegistrations.filter(
    (registration) => parseApiDate(registration.membership_expires_at).getTime() > now
  );
  const awaitingPayment = registrations.filter(
    (registration) => registration.status === 'approved' && registration.payment_status !== 'paid'
  );
  const expiringMemberships = activeRegistrations.filter((registration) => {
    const expiresAt = parseApiDate(registration.membership_expires_at).getTime();
    const noticeKey = `${registration.id}:${registration.membership_expires_at}`;
    return expiresAt - now <= 7 * 24 * 60 * 60 * 1000 && !dismissedExpiryNotices[noticeKey];
  });

  useEffect(() => {
    if (paidRegistrations.length === 0) {
      setSelectedRegId(null);
      return;
    }
    if (!selectedRegId || !paidRegistrations.some((r) => r.id === selectedRegId)) {
      const firstActive = activeRegistrations[0] || paidRegistrations[0];
      setSelectedRegId(firstActive.id);
    }
  }, [paidRegistrations, activeRegistrations, selectedRegId]);

  const dismissExpiryNotice = (registration) => {
    const noticeKey = `${registration.id}:${registration.membership_expires_at}`;
    setDismissedExpiryNotices({ ...dismissedExpiryNotices, [noticeKey]: true });
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">My Attendance</h1>
        <p className="text-sm text-slate-500 mt-1">
          Your complex manager records entry at the facility. View your monthly attendance calendar below.
        </p>
      </div>

      <div className="p-4 rounded-2xl border border-blue-200 bg-blue-50 text-blue-950 flex items-start gap-3">
        <ShieldCheck className="w-5 h-5 shrink-0 text-blue-700 mt-0.5" />
        <p className="text-xs leading-relaxed">
          At the facility, the complex manager operates the entry kiosk and records your attendance. Absent days are
          calculated automatically from your sport&apos;s operating days and facility holidays.
        </p>
      </div>

      {notices.length > 0 && (
        <div className="space-y-2">
          {notices.map((notice) => (
            <div
              key={notice.id}
              className={`p-3.5 rounded-2xl border text-xs flex items-start gap-2.5 ${
                notice.severity === 'danger'
                  ? 'border-rose-200 bg-rose-50 text-rose-900'
                  : notice.severity === 'warning'
                    ? 'border-amber-200 bg-amber-50 text-amber-900'
                    : notice.severity === 'success'
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                      : 'border-blue-200 bg-blue-50 text-blue-900'
              }`}
            >
              <Bell className="w-4 h-4 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold">{notice.title}</p>
                <p className="opacity-90 mt-0.5">{notice.message}</p>
              </div>
            </div>
          ))}
        </div>
      )}

      {!loadingRegs && paidRegistrations.length === 0 && (
        <div className="p-6 rounded-2xl border border-amber-200 bg-amber-50 flex items-start gap-3">
          <AlertCircle className="w-5 h-5 shrink-0 text-amber-700 mt-0.5" />
          <div>
            <p className="text-sm font-bold text-amber-950">No membership yet</p>
            <p className="text-xs text-amber-800 mt-1">
              Your monthly attendance calendar will appear after your sport application is approved and paid.
            </p>
            <Link to="/register-sport" className="inline-block mt-3">
              <Button variant="primary" size="sm">
                Join a sport <ArrowRight className="w-4 h-4 ml-1" />
              </Button>
            </Link>
          </div>
        </div>
      )}

      {!loadingRegs && awaitingPayment.length > 0 && (
        <div className="p-4 rounded-2xl border border-indigo-200 bg-indigo-50 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <p className="text-sm font-bold text-indigo-900">Payment required</p>
            <p className="text-xs text-indigo-700 mt-1">
              {awaitingPayment.length} approved application(s) become active after payment.
            </p>
          </div>
          <Link to="/register-sport">
            <Button variant="primary" size="sm">Complete payment</Button>
          </Link>
        </div>
      )}

      {expiringMemberships.length > 0 && (
        <div className="p-4 rounded-2xl border border-amber-300 bg-amber-50 text-amber-950" role="status" aria-live="polite">
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 shrink-0 text-amber-700 mt-0.5" />
            <div className="flex-1 space-y-3">
              {expiringMemberships.map((registration) => (
                <div key={registration.id} className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <p className="text-sm">
                    <span className="font-bold">{registration.sport?.name || 'Your sport'} membership</span>
                    {' '}at {registration.facility?.name || 'your complex'} ends on{' '}
                    <strong>{parseApiDate(registration.membership_expires_at).toLocaleDateString('en-IN')}</strong>.
                    Renew before it expires to keep attending.
                  </p>
                  <button
                    type="button"
                    onClick={() => dismissExpiryNotice(registration)}
                    className="self-start sm:self-center text-xs font-semibold underline underline-offset-2"
                  >
                    Dismiss
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {paidRegistrations.length > 0 && (
        <Card
          title="Monthly Attendance Calendar"
          subtitle="Select a sport membership to view your daily attendance"
          className="border border-slate-200"
        >
          {paidRegistrations.length > 1 && (
            <div className="flex flex-wrap gap-2 mb-5 pb-4 border-b border-slate-100">
              {paidRegistrations.map((reg) => {
                const isSelected = reg.id === selectedRegId;
                const isExpired = parseApiDate(reg.membership_expires_at).getTime() <= now;
                return (
                  <button
                    key={reg.id}
                    type="button"
                    onClick={() => setSelectedRegId(reg.id)}
                    className={`px-3.5 py-2 rounded-xl text-xs font-semibold border transition ${
                      isSelected
                        ? 'bg-blue-600 text-white border-blue-600 shadow-sm'
                        : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
                    }`}
                  >
                    {reg.sport?.name || 'Sport'} · {reg.facility?.name || 'Complex'}
                    {isExpired ? ' (Ended)' : ''}
                  </button>
                );
              })}
            </div>
          )}

          {selectedRegId && <AttendanceCalendar registrationId={selectedRegId} />}
        </Card>
      )}

      <Card title="Optional face entry enrollment" className="border border-slate-200">
        <p className="text-xs text-slate-600">
          One face enrollment covers all your sports at the complex manager&apos;s entry kiosk. You do not scan yourself
          here. Removing your face reference withdraws face consent across all sports (staff can still record entry manually).
        </p>
        <div className="mt-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <p className="text-xs font-semibold text-slate-700">
            {faceEnrollment.enrolled
              ? 'Face reference active'
              : faceEnrollment.needs_reenrollment
                ? 'Face reference needs updating'
                : 'No face reference enrolled'}
          </p>
          {faceEnrollment.enrolled || faceEnrollment.needs_reenrollment ? (
            <Button
              variant="secondary"
              size="sm"
              disabled={deleteFaceReferenceMutation.isPending}
              loading={deleteFaceReferenceMutation.isPending}
              onClick={() => {
                if (window.confirm('Delete your saved face reference and withdraw face-recognition consent?')) {
                  deleteFaceReferenceMutation.mutate();
                }
              }}
            >
              Remove face enrollment
            </Button>
          ) : (
            <Link to="/register-sport">
              <Button variant="secondary" size="sm">Manage sport registration</Button>
            </Link>
          )}
        </div>
      </Card>
    </div>
  );
}
