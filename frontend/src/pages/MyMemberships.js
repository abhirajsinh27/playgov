import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import Card from '../components/Card';
import Button from '../components/Button';
import toast from 'react-hot-toast';
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Bell,
  CalendarCheck,
  CheckCircle2,
  FileText,
  Receipt as ReceiptIcon,
  RefreshCw,
  Upload,
} from 'lucide-react';

const parseApiDate = (value) => new Date(
  typeof value === 'string' && !/[zZ]|[+-]\d{2}:\d{2}$/.test(value)
    ? `${value}Z`
    : value
);

export default function MyMemberships() {
  const queryClient = useQueryClient();
  const [reapplyId, setReapplyId] = useState(null);
  const [reapplyFile, setReapplyFile] = useState(null);
  const [renewCertPromptId, setRenewCertPromptId] = useState(null);
  const [renewFile, setRenewFile] = useState(null);

  const { data: registrations = [], isLoading } = useQuery({
    queryKey: ['my-registrations'],
    queryFn: () => api.get('/api/v1/registrations/my'),
  });

  const { data: notices = [] } = useQuery({
    queryKey: ['my-notices'],
    queryFn: () => api.get('/api/v1/registrations/my/notices'),
  });

  const reapplyMutation = useMutation({
    mutationFn: ({ id, file }) => {
      const formData = new FormData();
      if (file) formData.append('doctor_letter', file);
      return api.post(`/api/v1/registrations/${id}/reapply`, formData);
    },
    onSuccess: () => {
      toast.success('Application re-submitted for verification.');
      setReapplyId(null);
      setReapplyFile(null);
      queryClient.invalidateQueries(['my-registrations']);
      queryClient.invalidateQueries(['my-notices']);
    },
    onError: (err) => toast.error(err.message || 'Could not re-apply.'),
  });

  const renewMutation = useMutation({
    mutationFn: ({ id, file }) => {
      const formData = new FormData();
      if (file) formData.append('doctor_letter', file);
      return api.post(`/api/v1/registrations/${id}/renew`, formData);
    },
    onSuccess: () => {
      toast.success('Renewal submitted for manager approval.');
      setRenewCertPromptId(null);
      setRenewFile(null);
      queryClient.invalidateQueries(['my-registrations']);
      queryClient.invalidateQueries(['my-notices']);
    },
    onError: (err, variables) => {
      if (err.message && err.message.includes('180 days')) {
        setRenewCertPromptId(variables.id);
        toast.error('Your doctor certificate is 180+ days old. Please upload a new one.');
      } else {
        toast.error(err.message || 'Could not renew membership.');
      }
    },
  });

  const now = Date.now();

  const renderStatus = (reg) => {
    if (reg.status === 'pending') {
      return {
        label: 'Applied — Waiting for manager verification',
        badgeClass: 'bg-amber-100 text-amber-800',
      };
    }
    if (reg.status === 'rejected') {
      return {
        label: `Rejected: ${reg.rejection_reason || 'Please review and re-apply'}`,
        badgeClass: 'bg-rose-100 text-rose-800',
      };
    }
    if (reg.status === 'suspended') {
      return {
        label: `Suspended: ${reg.suspension_reason || 'Contact complex manager'} (No refunds)`,
        badgeClass: 'bg-rose-100 text-rose-900',
      };
    }
    if (reg.status === 'approved' && reg.payment_status !== 'paid') {
      return {
        label: 'Approved — Payment required to activate',
        badgeClass: 'bg-indigo-100 text-indigo-800',
      };
    }
    if (reg.status === 'approved' && reg.payment_status === 'paid' && reg.membership_expires_at) {
      const exp = parseApiDate(reg.membership_expires_at);
      const diffDays = Math.ceil((exp.getTime() - now) / (24 * 60 * 60 * 1000));
      if (exp.getTime() <= now) {
        return {
          label: `Expired on ${exp.toLocaleDateString('en-IN')}`,
          badgeClass: 'bg-slate-200 text-slate-700',
          expired: true,
          daysLeft: 0,
        };
      }
      return {
        label: `Paid and active until ${exp.toLocaleDateString('en-IN')}`,
        badgeClass: 'bg-emerald-100 text-emerald-800',
        active: true,
        daysLeft: Math.max(0, diffDays),
      };
    }
    return { label: reg.status, badgeClass: 'bg-slate-100 text-slate-700' };
  };

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">My Memberships</h1>
          <p className="text-sm text-slate-500 mt-1">
            Track your applications, payments, receipts, and one-click renewals.
          </p>
        </div>
        <Link to="/register-sport">
          <Button variant="primary" size="sm">
            Join a Sport <ArrowRight className="w-4 h-4 ml-1" />
          </Button>
        </Link>
      </div>

      {notices.length > 0 && (
        <Card title="Notices" className="border border-slate-200">
          <div className="space-y-2.5">
            {notices.map((notice) => {
              const colorMap = {
                danger: 'border-rose-200 bg-rose-50 text-rose-900',
                warning: 'border-amber-200 bg-amber-50 text-amber-900',
                success: 'border-emerald-200 bg-emerald-50 text-emerald-900',
                info: 'border-blue-200 bg-blue-50 text-blue-900',
              };
              return (
                <div
                  key={notice.id}
                  className={`p-3 rounded-xl border text-xs flex items-start gap-2.5 ${colorMap[notice.severity] || colorMap.info}`}
                >
                  <Bell className="w-4 h-4 shrink-0 mt-0.5" />
                  <div>
                    <p className="font-bold">{notice.title}</p>
                    <p className="opacity-90 mt-0.5">{notice.message}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      {isLoading && (
        <div className="py-12 text-center text-sm text-slate-500">Loading memberships...</div>
      )}

      {!isLoading && registrations.length === 0 && (
        <Card className="border border-slate-200 text-center py-10">
          <FileText className="w-10 h-10 text-slate-300 mx-auto mb-2" />
          <p className="text-sm font-bold text-slate-800">No applications or memberships yet</p>
          <p className="text-xs text-slate-500 mt-1">
            Browse complexes and apply for a sport to get started.
          </p>
          <Link to="/register-sport" className="inline-block mt-4">
            <Button variant="primary" size="sm">Join a Sport</Button>
          </Link>
        </Card>
      )}

      <div className="space-y-4">
        {registrations.map((reg) => {
          const st = renderStatus(reg);
          return (
            <Card key={reg.id} className="border border-slate-200">
              <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <h2 className="text-lg font-bold text-slate-900">
                      {reg.sport?.name || 'Sport'}
                    </h2>
                    <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${st.badgeClass}`}>
                      {st.label}
                    </span>
                    {st.active && (
                      <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-blue-50 text-blue-700">
                        {st.daysLeft} day(s) left
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-600">
                    {reg.facility?.name || 'Sports Complex'} · Applied on{' '}
                    {new Date(reg.created_at).toLocaleDateString('en-IN')}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {reg.status === 'approved' && reg.payment_status !== 'paid' && (
                    <Link to="/register-sport">
                      <Button variant="primary" size="sm">Pay Fee</Button>
                    </Link>
                  )}

                  {reg.status === 'rejected' && (
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => {
                        setReapplyId(reapplyId === reg.id ? null : reg.id);
                        setReapplyFile(null);
                      }}
                    >
                      <RefreshCw className="w-3.5 h-3.5 mr-1.5" /> Fix and re-apply
                    </Button>
                  )}

                  {reg.payment_status === 'paid' && (
                    <>
                      <Link to={`/receipt/${reg.id}`}>
                        <Button variant="secondary" size="sm">
                          <ReceiptIcon className="w-3.5 h-3.5 mr-1.5" /> Receipt
                        </Button>
                      </Link>
                      <Link to="/attendance">
                        <Button variant="secondary" size="sm">
                          <CalendarCheck className="w-3.5 h-3.5 mr-1.5" /> Attendance
                        </Button>
                      </Link>
                      {(st.expired || (st.active && st.daysLeft <= 7)) && (
                        <Button
                          variant="primary"
                          size="sm"
                          loading={renewMutation.isPending}
                          onClick={() => renewMutation.mutate({ id: reg.id, file: null })}
                        >
                          <RefreshCw className="w-3.5 h-3.5 mr-1.5" /> Renew
                        </Button>
                      )}
                    </>
                  )}
                </div>
              </div>

              {reapplyId === reg.id && (
                <div className="mt-4 pt-4 border-t border-slate-100 space-y-3">
                  <p className="text-xs text-slate-600">
                    Upload an updated doctor&apos;s certificate (optional if your previous certificate is still valid) and re-submit.
                  </p>
                  <div className="flex flex-col sm:flex-row sm:items-center gap-3">
                    <input
                      type="file"
                      accept=".jpg,.jpeg,.png,.pdf"
                      onChange={(e) => setReapplyFile(e.target.files?.[0] || null)}
                      className="text-xs text-slate-600"
                    />
                    <Button
                      variant="primary"
                      size="sm"
                      loading={reapplyMutation.isPending}
                      onClick={() => reapplyMutation.mutate({ id: reg.id, file: reapplyFile })}
                    >
                      <Upload className="w-3.5 h-3.5 mr-1.5" /> Submit Re-application
                    </Button>
                  </div>
                </div>
              )}

              {renewCertPromptId === reg.id && (
                <div className="mt-4 pt-4 border-t border-amber-200 bg-amber-50/50 p-3 rounded-xl space-y-2">
                  <p className="text-xs font-semibold text-amber-900">
                    Your previous doctor certificate is 180+ days old. Upload a new certificate to renew:
                  </p>
                  <div className="flex flex-col sm:flex-row sm:items-center gap-3">
                    <input
                      type="file"
                      accept=".jpg,.jpeg,.png,.pdf"
                      onChange={(e) => setRenewFile(e.target.files?.[0] || null)}
                      className="text-xs text-slate-600"
                    />
                    <Button
                      variant="primary"
                      size="sm"
                      disabled={!renewFile}
                      loading={renewMutation.isPending}
                      onClick={() => renewMutation.mutate({ id: reg.id, file: renewFile })}
                    >
                      Upload & Renew
                    </Button>
                  </div>
                </div>
              )}
            </Card>
          );
        })}
      </div>
    </div>
  );
}
