import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { api } from '../../services/api';
import Button from '../../components/Button';
import CertificateLink from '../../components/CertificateLink';
import Modal from '../../components/Modal';
import { inputClass, formatDate, PageTitle } from '../common';

export function ManagerApplicationsPage() {
  const [rejecting, setRejecting] = useState(null);
  const [reason, setReason] = useState('');
  const queryClient = useQueryClient();
  const { data = { to_verify: [], approved_waiting_payment: [] }, isLoading, error } = useQuery({
    queryKey: ['manager-applications'],
    queryFn: () => api.get('/api/v1/registrations/manager/applications'),
    refetchInterval: 30000,
  });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['manager-applications'] });
    queryClient.invalidateQueries({ queryKey: ['manager-today'] });
  };
  const approveMutation = useMutation({
    mutationFn: (id) => api.patch(`/api/v1/registrations/${id}/approve`),
    onSuccess: () => { toast.success('Application approved.'); refresh(); },
    onError: (err) => toast.error(err.message || 'Could not approve this application.'),
  });
  const rejectMutation = useMutation({
    mutationFn: ({ id, message }) => api.patch(`/api/v1/registrations/${id}/reject`, { reason: message }),
    onSuccess: () => { toast.success('Application rejected.'); setRejecting(null); setReason(''); refresh(); },
    onError: (err) => toast.error(err.message || 'Could not reject this application.'),
  });
  const calculateAge = (birthDate) => {
    if (!birthDate) return 'Not provided';
    const birth = new Date(`${birthDate}T00:00:00`);
    const current = new Date();
    let age = current.getFullYear() - birth.getFullYear();
    if (current.getMonth() < birth.getMonth() || (current.getMonth() === birth.getMonth() && current.getDate() < birth.getDate())) age -= 1;
    return `${age} years`;
  };
  const applicationCard = (application, pending) => (
    <article key={application.id} className="rounded-2xl border border-slate-200 bg-white p-4">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="space-y-2">
          <div>
            <h3 className="font-bold text-slate-900">{application.user?.full_name || 'Citizen'}</h3>
            <p className="text-xs text-slate-500">{application.user?.email} · {application.user?.phone || 'Phone not provided'}</p>
            <p className="text-xs text-slate-500">Age: {calculateAge(application.user?.date_of_birth)} · Emergency contact: {application.user?.emergency_contact_name || 'Not provided'} {application.user?.emergency_contact_phone || ''}</p>
          </div>
          <p className="text-sm text-slate-700">{application.sport?.name} · {application.facility?.name}</p>
          <p className="text-xs text-slate-500">Submitted {formatDate(application.created_at)} · {application.days_waiting} days waiting</p>
          {application.seats_left !== null && <p className={`text-xs font-semibold ${application.seats_left === 0 ? 'text-rose-700' : 'text-emerald-700'}`}>{application.seats_left === 0 ? 'Sport is full; approval is blocked.' : `${application.seats_left} seats left`}</p>}
          {application.doctor_letter_path && <CertificateLink endpoint={application.doctor_letter_path} />}
        </div>
        {pending && (
          <div className="flex shrink-0 gap-2">
            <Button size="sm" variant="success" disabled={application.seats_left === 0} loading={approveMutation.isPending} onClick={() => approveMutation.mutate(application.id)}>Approve</Button>
            <Button size="sm" variant="danger" onClick={() => { setReason(''); setRejecting(application); }}>Reject</Button>
          </div>
        )}
      </div>
    </article>
  );
  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle title="Applications" subtitle="Review fitness certificates, confirm member details, and make a reasoned decision." />
      {error && <p className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error.message}</p>}
      {isLoading ? <p className="py-12 text-center text-sm text-slate-500">Loading applications…</p> : (
        <>
          <section className="space-y-3"><h2 className="text-lg font-bold text-slate-900">To verify ({data.to_verify.length})</h2>{data.to_verify.length ? data.to_verify.map((app) => applicationCard(app, true)) : <p className="rounded-xl bg-white p-5 text-sm text-slate-500">No applications need verification.</p>}</section>
          <section className="space-y-3"><h2 className="text-lg font-bold text-slate-900">Approved, waiting for payment ({data.approved_waiting_payment.length})</h2>{data.approved_waiting_payment.length ? data.approved_waiting_payment.map((app) => applicationCard(app, false)) : <p className="rounded-xl bg-white p-5 text-sm text-slate-500">No approved applications are waiting for payment.</p>}</section>
        </>
      )}
      <Modal isOpen={Boolean(rejecting)} onClose={() => setRejecting(null)} title="Reject application">
        <form onSubmit={(event) => { event.preventDefault(); if (reason.trim()) rejectMutation.mutate({ id: rejecting.id, message: reason.trim() }); }}>
          <p className="mb-3 text-sm text-slate-600">Give {rejecting?.user?.full_name || 'the applicant'} a clear reason. They will be able to see it.</p>
          <textarea className={inputClass} rows={3} required value={reason} onChange={(event) => setReason(event.target.value)} />
          <Button className="mt-3 w-full" type="submit" disabled={!reason.trim()} loading={rejectMutation.isPending}>Reject application</Button>
        </form>
      </Modal>
    </div>
  );
}
