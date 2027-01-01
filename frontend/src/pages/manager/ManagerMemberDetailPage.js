import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { api } from '../../services/api';
import AttendanceCalendar from '../../components/AttendanceCalendar';
import Button from '../../components/Button';
import Card from '../../components/Card';
import CertificateLink from '../../components/CertificateLink';
import Modal from '../../components/Modal';
import { inputClass, buttonClass, formatDate, PageTitle } from '../common';

export function ManagerMemberDetailPage() {
  const { userId } = useParams();
  const queryClient = useQueryClient();
  const [reasonAction, setReasonAction] = useState(null);
  const [reason, setReason] = useState('');
  const { data, isLoading, error } = useQuery({
    queryKey: ['manager-member-detail', userId],
    queryFn: () => api.get(`/api/v1/admin/members/${userId}/detail`),
  });
  const statusMutation = useMutation({
    mutationFn: ({ registrationId, action, message }) => api.post(`/api/v1/registrations/${registrationId}/${action}`, { reason: message }),
    onSuccess: () => {
      toast.success(reasonAction?.action === 'suspend' ? 'Membership suspended.' : 'Membership reinstated.');
      setReasonAction(null);
      setReason('');
      queryClient.invalidateQueries({ queryKey: ['manager-member-detail', userId] });
      queryClient.invalidateQueries({ queryKey: ['manager-members'] });
    },
    onError: (err) => toast.error(err.message || 'Could not update membership.'),
  });
  if (isLoading) return <p className="py-16 text-center text-sm text-slate-500">Loading member…</p>;
  if (error || !data) return <p className="mx-auto max-w-3xl p-8 text-sm text-rose-700">{error?.message || 'Member not found.'}</p>;
  const member = data.user;

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle title={member.full_name || member.email} subtitle="Member profile and membership history" />
      <Card title="Profile" className="border border-slate-200">
        <div className="grid gap-3 text-sm sm:grid-cols-2">
          <p><strong>Email:</strong> {member.email}</p><p><strong>Phone:</strong> {member.phone || '—'}</p>
          <p><strong>Date of birth:</strong> {formatDate(member.date_of_birth)}</p><p><strong>Address:</strong> {member.address || '—'}</p>
          <p><strong>Emergency contact:</strong> {member.emergency_contact_name || '—'} {member.emergency_contact_phone || ''}</p>
        </div>
      </Card>
      {data.registrations.map((registration) => (
        <Card key={registration.id} title={`${registration.sport?.name || 'Sport'} · ${registration.status}`} subtitle={`${registration.facility?.name || ''} · expires ${formatDate(registration.membership_expires_at)}`} className="border border-slate-200">
          <div className="mb-4 flex flex-wrap gap-2">
            {registration.doctor_letter_path && <CertificateLink endpoint={registration.doctor_letter_path} />}
            {registration.payment_status === 'paid' && <Link className={buttonClass} to={`/receipt/${registration.id}`}>Receipt</Link>}
            {registration.status === 'suspended' ? (
              <Button variant="secondary" size="sm" onClick={() => { setReason(''); setReasonAction({ registrationId: registration.id, action: 'reinstate' }); }}>Reinstate</Button>
            ) : registration.status === 'approved' && registration.payment_status === 'paid' && (
              <Button variant="danger" size="sm" onClick={() => { setReason(''); setReasonAction({ registrationId: registration.id, action: 'suspend' }); }}>Suspend</Button>
            )}
          </div>
          {registration.status === 'suspended' && <p className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">Suspension reason: {registration.suspension_reason || 'No reason recorded.'}</p>}
          {registration.payment_status === 'paid' && (
            <AttendanceCalendar
              registrationId={registration.id}
              endpoint={`/api/v1/admin/members/${userId}/monthly`}
              showRenewBanner={false}
            />
          )}
        </Card>
      ))}
      <Modal isOpen={Boolean(reasonAction)} onClose={() => setReasonAction(null)} title={reasonAction?.action === 'suspend' ? 'Suspend membership' : 'Reinstate membership'}>
        <form onSubmit={(event) => { event.preventDefault(); if (reason.trim()) statusMutation.mutate({ ...reasonAction, message: reason.trim() }); }}>
          <label className="block text-sm text-slate-700">Reason (required)
            <textarea className={`${inputClass} mt-1`} rows={3} value={reason} onChange={(event) => setReason(event.target.value)} required />
          </label>
          <Button type="submit" className="mt-3 w-full" disabled={!reason.trim()} loading={statusMutation.isPending}>Save</Button>
        </form>
      </Modal>
    </div>
  );
}
