import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { Search } from 'lucide-react';
import { api } from '../../services/api';
import Button from '../../components/Button';
import Card from '../../components/Card';
import Modal from '../../components/Modal';
import { inputClass, PageTitle } from '../common';

export function ManagerTodayPage() {
  const [search, setSearch] = useState('');
  const [undoing, setUndoing] = useState(null);
  const [manualFor, setManualFor] = useState(null);
  const [identityVerified, setIdentityVerified] = useState(false);
  const [reason, setReason] = useState('');
  const queryClient = useQueryClient();
  const { data: boards = [], isLoading, error } = useQuery({
    queryKey: ['manager-today', search],
    queryFn: () => api.get(`/api/v1/attendance/manager/today${search ? `?search=${encodeURIComponent(search)}` : ''}`),
    refetchInterval: 30000,
  });
  const { data: managerApplications = { to_verify: [] } } = useQuery({
    queryKey: ['manager-pending-applications'],
    queryFn: () => api.get('/api/v1/registrations/manager/applications'),
    refetchInterval: 30000,
  });
  const { data: expiringMemberships = { total: 0 } } = useQuery({
    queryKey: ['manager-membership-expiries'],
    queryFn: () => api.get('/api/v1/registrations/manager/members?status=expiring&limit=100'),
    refetchInterval: 30000,
  });
  const pendingCount = managerApplications.to_verify?.length || 0;
  const expiringCount = expiringMemberships.total || 0;
  const undoMutation = useMutation({
    mutationFn: ({ id, message }) => api.post(`/api/v1/attendance/manager/entries/${id}/undo`, { reason: message }),
    onSuccess: () => {
      toast.success('Today’s attendance entry was undone.');
      setUndoing(null);
      setReason('');
      queryClient.invalidateQueries({ queryKey: ['manager-today'] });
      queryClient.invalidateQueries({ queryKey: ['admin-attendance-logs'] });
    },
    onError: (err) => toast.error(err.message || 'Could not undo the entry.'),
  });
  const manualMutation = useMutation({
    mutationFn: ({ registrationId, message }) => api.post('/api/v1/attendance/manager/manual-entry', {
      registration_id: registrationId,
      reason: message,
      identity_verified: identityVerified,
    }),
    onSuccess: () => {
      toast.success('Manual entry recorded.');
      setManualFor(null);
      setIdentityVerified(false);
      setReason('');
      queryClient.invalidateQueries({ queryKey: ['manager-today'] });
    },
    onError: (err) => toast.error(err.message || 'Could not record manual entry.'),
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle
        title="Today"
        subtitle="Live attendance for your complex. Counts refresh automatically."
        action={<Link to="/attendance-kiosk"><Button variant="primary">Open kiosk</Button></Link>}
      />
      <div className="grid gap-3 sm:grid-cols-3">
        <Link to="/manager/applications" className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-amber-800">Pending applications</p>
          <p className="mt-1 text-2xl font-extrabold text-amber-900">{pendingCount}</p>
        </Link>
        <Link to="/manager/members" className="rounded-2xl border border-blue-200 bg-blue-50 p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-blue-800">Memberships expiring in 7 days</p>
          <p className="mt-1 text-2xl font-extrabold text-blue-900">{expiringCount}</p>
        </Link>
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-slate-500">Today’s date</p>
          <p className="mt-1 text-lg font-bold text-slate-900">{new Date().toLocaleDateString('en-IN', { dateStyle: 'full' })}</p>
        </div>
      </div>

      <label className="relative block max-w-md">
        <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <input className={`${inputClass} pl-9`} value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search today’s members" />
      </label>

      {error && <p className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error.message}</p>}
      {isLoading ? <p className="py-12 text-center text-sm text-slate-500">Loading today’s attendance…</p> : (
        <div className="space-y-4">
          {boards.map((board) => {
            const unavailable = board.is_holiday || !board.is_operating_day || board.is_temporarily_closed;
            let unavailableReason = board.is_holiday
              ? `Holiday${board.holiday_reason ? `: ${board.holiday_reason}` : ''}`
              : board.is_temporarily_closed
                ? `Temporarily closed${board.closure_reason ? `: ${board.closure_reason}` : ''}`
                : !board.is_operating_day
                  ? 'This sport does not operate today.'
                  : '';
            return (
              <Card key={board.sport_id} className="border border-slate-200">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h2 className="text-lg font-bold text-slate-900">{board.sport_name}</h2>
                    <p className="mt-1 text-xs text-slate-500">
                      {board.start_time && board.end_time
                        ? `${board.start_time.slice(0, 5)}–${board.end_time.slice(0, 5)}`
                        : 'Time slot not set'}
                    </p>
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="rounded-xl bg-slate-50 px-3 py-2"><strong className="block text-lg">{board.expected_count}</strong><span className="text-[10px] text-slate-500">Expected</span></div>
                    <div className="rounded-xl bg-emerald-50 px-3 py-2"><strong className="block text-lg text-emerald-800">{board.arrived_count}</strong><span className="text-[10px] text-slate-500">Arrived</span></div>
                    <div className="rounded-xl bg-amber-50 px-3 py-2"><strong className="block text-lg text-amber-800">{unavailable ? '—' : board.not_arrived_count}</strong><span className="text-[10px] text-slate-500">Not arrived</span></div>
                  </div>
                </div>
                {unavailable && (
                  <p className="mt-4 rounded-lg bg-amber-50 px-3 py-2 text-sm font-medium text-amber-900">{unavailableReason} Absence is not counted today.</p>
                )}
                {!unavailable && board.members.length > 0 && (
                  <div className="mt-4 divide-y divide-slate-100 border-t border-slate-100">
                    {board.members.map((member) => (
                      <div key={member.registration_id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                        <div>
                          <Link to={`/manager/members/${member.user_id}`} className="text-sm font-semibold text-slate-900 hover:text-blue-700">{member.full_name || member.email}</Link>
                          <p className="text-xs text-slate-500">{member.email}{member.arrived ? ` · Arrived ${member.entry_time || ''}` : ' · Not arrived'}</p>
                        </div>
                        {member.attendance_id && (
                          <Button variant="outline" size="sm" onClick={() => { setReason(''); setUndoing({ id: member.attendance_id, name: member.full_name || member.email }); }}>
                            Undo entry
                          </Button>
                        )}
                        {!member.arrived && (
                          <Button variant="secondary" size="sm" onClick={() => { setReason(''); setIdentityVerified(false); setManualFor({ id: member.registration_id, name: member.full_name || member.email }); }}>
                            Manual entry
                          </Button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                {!unavailable && board.members.length === 0 && <p className="mt-4 text-sm text-slate-500">No members match this search.</p>}
              </Card>
            );
          })}
          {boards.length === 0 && !error && <p className="py-12 text-center text-sm text-slate-500">No sports are configured for this complex yet.</p>}
        </div>
      )}

      <Modal isOpen={Boolean(undoing)} onClose={() => setUndoing(null)} title="Undo attendance entry">
        <form onSubmit={(event) => { event.preventDefault(); if (reason.trim()) undoMutation.mutate({ id: undoing.id, message: reason.trim() }); }}>
          <p className="mb-3 text-sm text-slate-600">Undo today’s entry for {undoing?.name}. A reason is required and will be recorded in the audit log.</p>
          <textarea className={inputClass} rows={3} value={reason} onChange={(event) => setReason(event.target.value)} required minLength={1} placeholder="Reason for undoing the entry" />
          <Button type="submit" className="mt-3 w-full" loading={undoMutation.isPending} disabled={!reason.trim()}>Confirm undo</Button>
        </form>
      </Modal>
      <Modal isOpen={Boolean(manualFor)} onClose={() => setManualFor(null)} title="Record manual entry">
        <form onSubmit={(event) => { event.preventDefault(); if (reason.trim() && identityVerified) manualMutation.mutate({ registrationId: manualFor.id, message: reason.trim() }); }}>
          <p className="mb-3 text-sm text-slate-600">Confirm the member’s identity in person and explain why the manager is recording entry manually.</p>
          <label className="mb-3 flex items-start gap-2 text-sm"><input type="checkbox" checked={identityVerified} onChange={(event) => setIdentityVerified(event.target.checked)} />I verified {manualFor?.name} in person.</label>
          <textarea className={inputClass} rows={3} value={reason} onChange={(event) => setReason(event.target.value)} required placeholder="Reason for manual entry" />
          <Button type="submit" className="mt-3 w-full" loading={manualMutation.isPending} disabled={!reason.trim() || !identityVerified}>Record entry</Button>
        </form>
      </Modal>
    </div>
  );
}
