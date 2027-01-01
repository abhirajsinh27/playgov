import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { Clipboard, Search } from 'lucide-react';
import { api } from '../../services/api';
import Button from '../../components/Button';
import Card from '../../components/Card';
import Modal from '../../components/Modal';
import { inputClass, buttonClass, PageTitle } from '../common';

export function AdminManagersPage() {
  const [search, setSearch] = useState('');
  const [facilityId, setFacilityId] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(0);
  const [formOpen, setFormOpen] = useState(false);
  const [createdManager, setCreatedManager] = useState(null);
  const [editingManager, setEditingManager] = useState(null);
  const [form, setForm] = useState({ full_name: '', email: '', facility_id: '' });
  const [editForm, setEditForm] = useState({ full_name: '', facility_id: '' });
  const queryClient = useQueryClient();
  const { data: complexes = [] } = useQuery({ queryKey: ['admin-facilities'], queryFn: () => api.get('/api/v1/facilities/') });
  const { data } = useQuery({
    queryKey: ['admin-managers', search, facilityId, statusFilter, page],
    queryFn: () => {
      const params = new URLSearchParams({ offset: String(page * 25), limit: '25' });
      if (search) params.set('search', search);
      if (facilityId) params.set('facility_id', facilityId);
      if (statusFilter) params.set('is_active', statusFilter);
      return api.get(`/api/v1/admin/managers?${params}`);
    },
  });
  const createMutation = useMutation({
    mutationFn: (payload) => api.post('/api/v1/admin/managers', payload),
    onSuccess: (manager) => {
      setCreatedManager(manager);
      setFormOpen(false);
      setForm({ full_name: '', email: '', facility_id: '' });
      queryClient.invalidateQueries({ queryKey: ['admin-managers'] });
      toast.success('Manager account created.');
    },
    onError: (err) => toast.error(err.message || 'Could not create manager.'),
  });
  const activeMutation = useMutation({
    mutationFn: ({ id, is_active }) => api.patch(`/api/v1/admin/managers/${id}/active`, { is_active }),
    onSuccess: (manager) => {
      queryClient.invalidateQueries({ queryKey: ['admin-managers'] });
      if (manager.warning) toast(manager.warning);
    },
    onError: (err) => toast.error(err.message || 'Could not update manager status.'),
  });
  const updateMutation = useMutation({
    mutationFn: ({ id, payload }) => api.patch(`/api/v1/admin/managers/${id}`, payload),
    onSuccess: (manager) => {
      queryClient.invalidateQueries({ queryKey: ['admin-managers'] });
      setEditingManager(null);
      if (manager.warning) toast(manager.warning);
      else toast.success('Manager details updated.');
    },
    onError: (err) => toast.error(err.message || 'Could not update manager.'),
  });
  const resetMutation = useMutation({
    mutationFn: (id) => api.post(`/api/v1/admin/managers/${id}/reset-password`),
    onSuccess: (result) => setCreatedManager({ temporary_password: result.temporary_password, full_name: 'Password reset complete' }),
    onError: (err) => toast.error(err.message || 'Could not reset password.'),
  });
  const copyPassword = async () => {
    try {
      await navigator.clipboard.writeText(createdManager.temporary_password);
      toast.success('Temporary password copied.');
    } catch {
      toast.error('Could not copy the password. Select and copy it manually.');
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle title="Managers" subtitle="Manage complex manager accounts. Temporary passwords are shown only once." action={<Button onClick={() => setFormOpen(true)}>Add manager</Button>} />
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="text-xs font-semibold text-slate-700">
          Search
          <input className={`${inputClass} mt-1`} value={search} onChange={(event) => { setSearch(event.target.value); setPage(0); }} placeholder="Search name or email" />
        </label>
        <label className="text-xs font-semibold text-slate-700">
          Complex
          <select className={`${inputClass} mt-1`} value={facilityId} onChange={(event) => { setFacilityId(event.target.value); setPage(0); }}>
            <option value="">All complexes</option>{complexes.map((complex) => <option key={complex.id} value={complex.id}>{complex.name}</option>)}
          </select>
        </label>
        <label className="text-xs font-semibold text-slate-700">
          Status
          <select className={`${inputClass} mt-1`} value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value); setPage(0); }}>
            <option value="">All statuses</option><option value="true">Active</option><option value="false">Inactive</option>
          </select>
        </label>
      </div>
      <Card title={`Complex managers (${data?.total ?? 0})`} className="border border-slate-200">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="p-3">Name</th><th className="p-3">Email</th><th className="p-3">Complex</th><th className="p-3">Status</th><th className="p-3">Actions</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{(data?.items || []).map((manager) => <tr key={manager.id} className="hover:bg-slate-50/60">
              <td className="p-3 font-semibold text-slate-900">{manager.full_name || '—'}</td><td className="p-3 text-slate-600">{manager.email}</td><td className="p-3 text-slate-600">{manager.facility_name || 'Not assigned'}</td><td className="p-3"><span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-bold ${manager.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{manager.is_active ? 'Active' : 'Inactive'}</span></td>
              <td className="flex flex-wrap gap-2 p-3">
                <button className={buttonClass} onClick={() => { setEditingManager(manager); setEditForm({ full_name: manager.full_name || '', facility_id: manager.facility_id || '' }); }}>Edit</button>
                <button className={buttonClass} onClick={() => resetMutation.mutate(manager.id)} disabled={resetMutation.isPending}>Reset password</button>
                <button className={buttonClass} onClick={() => {
                  if (manager.is_active && window.confirm(`Deactivate ${manager.full_name || manager.email}?${manager.facility_name ? `\n${manager.facility_name} may have no active manager after this change.` : ''}`)) {
                    activeMutation.mutate({ id: manager.id, is_active: false });
                  } else if (!manager.is_active) activeMutation.mutate({ id: manager.id, is_active: true });
                }}>{manager.is_active ? 'Deactivate' : 'Reactivate'}</button>
              </td>
            </tr>)}
            {!data?.items?.length && <tr><td className="p-6 text-center text-slate-500" colSpan={5}>No complex managers found.</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="mt-4 flex justify-end gap-2"><button className={buttonClass} disabled={page === 0} onClick={() => setPage((value) => value - 1)}>Previous</button><span className="px-2 py-1 text-xs">Page {page + 1}</span><button className={buttonClass} disabled={(page + 1) * 25 >= (data?.total || 0)} onClick={() => setPage((value) => value + 1)}>Next</button></div>
      </Card>
      <Modal isOpen={formOpen} onClose={() => setFormOpen(false)} title="Add manager">
        <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); createMutation.mutate(form); }}>
          <label className="block text-sm">Full name<input className={`${inputClass} mt-1`} required value={form.full_name} onChange={(event) => setForm({ ...form, full_name: event.target.value })} /></label>
          <label className="block text-sm">Official email<input className={`${inputClass} mt-1`} type="email" required value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></label>
          <label className="block text-sm">Complex<select className={`${inputClass} mt-1`} required value={form.facility_id} onChange={(event) => setForm({ ...form, facility_id: event.target.value })}><option value="">Select a complex</option>{complexes.map((complex) => <option key={complex.id} value={complex.id}>{complex.name}</option>)}</select></label>
          <Button className="w-full" type="submit" loading={createMutation.isPending}>Create manager</Button>
        </form>
      </Modal>
      <Modal isOpen={Boolean(editingManager)} onClose={() => setEditingManager(null)} title="Edit manager">
        <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); updateMutation.mutate({ id: editingManager.id, payload: editForm }); }}>
          <label className="block text-sm">Full name<input className={`${inputClass} mt-1`} required value={editForm.full_name} onChange={(event) => setEditForm({ ...editForm, full_name: event.target.value })} /></label>
          <label className="block text-sm">Assigned complex<select className={`${inputClass} mt-1`} required value={editForm.facility_id} onChange={(event) => setEditForm({ ...editForm, facility_id: event.target.value })}>{complexes.map((complex) => <option key={complex.id} value={complex.id}>{complex.name}</option>)}</select></label>
          <Button className="w-full" type="submit" loading={updateMutation.isPending}>Save manager</Button>
        </form>
      </Modal>
      <Modal isOpen={Boolean(createdManager)} onClose={() => setCreatedManager(null)} title={createdManager?.full_name || 'Temporary password'}>
        <p className="text-sm text-slate-600">Copy this password now. It will not be available again. The manager must change it at first sign-in.</p>
        <div className="mt-3 flex items-center gap-2"><code className="flex-1 select-all break-all rounded-lg bg-slate-100 p-3">{createdManager?.temporary_password}</code><Button variant="outline" onClick={copyPassword}><Clipboard className="h-4 w-4" /></Button></div>
      </Modal>
    </div>
  );
}
