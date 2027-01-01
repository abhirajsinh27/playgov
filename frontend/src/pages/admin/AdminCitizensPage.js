import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { api } from '../../services/api';
import Card from '../../components/Card';
import { inputClass, buttonClass, PageTitle } from '../common';

export function AdminCitizensPage() {
  const [search, setSearch] = useState('');
  const [isActive, setIsActive] = useState('');
  const [page, setPage] = useState(0);
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ['admin-citizens', search, isActive, page],
    queryFn: () => {
      const params = new URLSearchParams({ offset: String(page * 25), limit: '25' });
      if (search) params.set('search', search);
      if (isActive) params.set('is_active', isActive);
      return api.get(`/api/v1/admin/citizens?${params}`);
    },
  });
  const mutation = useMutation({
    mutationFn: ({ id, active }) => api.patch(`/api/v1/admin/users/${id}/active`, { is_active: active }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-citizens'] });
      toast.success('Citizen status updated.');
    },
    onError: (err) => toast.error(err.message || 'Could not update citizen status.'),
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle title="Citizens" subtitle="Support directory of registered citizens. Account actions do not change roles." />

      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs font-semibold text-slate-700">
          Search
          <input
            className={`${inputClass} mt-1`}
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(0);
            }}
            placeholder="Search name, email or phone"
          />
        </label>
        <label className="text-xs font-semibold text-slate-700">
          Status
          <select
            className={`${inputClass} mt-1`}
            value={isActive}
            onChange={(event) => {
              setIsActive(event.target.value);
              setPage(0);
            }}
          >
            <option value="">All statuses</option>
            <option value="true">Active</option>
            <option value="false">Inactive</option>
          </select>
        </label>
      </div>

      <Card title={`Citizens (${data?.total ?? 0})`} className="border border-slate-200">
        {isLoading ? (
          <p className="py-8 text-center text-sm text-slate-500">Loading citizens…</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="p-3">Name</th>
                  <th className="p-3">Email</th>
                  <th className="p-3">Phone</th>
                  <th className="p-3">Registrations</th>
                  <th className="p-3">Status</th>
                  <th className="p-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data?.items || []).map((citizen) => (
                  <tr key={citizen.id} className="hover:bg-slate-50/60">
                    <td className="p-3 font-semibold text-slate-900">{citizen.full_name || '—'}</td>
                    <td className="p-3 text-slate-600">{citizen.email}</td>
                    <td className="p-3 text-slate-600">{citizen.phone || '—'}</td>
                    <td className="p-3">{citizen.registrations_count}</td>
                    <td className="p-3">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-bold ${
                          citizen.is_active
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-rose-100 text-rose-800'
                        }`}
                      >
                        {citizen.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="p-3 text-right">
                      <button
                        type="button"
                        className={buttonClass}
                        disabled={mutation.isPending}
                        onClick={() => mutation.mutate({ id: citizen.id, active: !citizen.is_active })}
                      >
                        {citizen.is_active ? 'Deactivate' : 'Reactivate'}
                      </button>
                    </td>
                  </tr>
                ))}
                {!data?.items?.length && (
                  <tr>
                    <td className="p-6 text-center text-slate-500" colSpan={6}>
                      No citizens found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
        <div className="mt-4 flex items-center justify-end gap-2">
          <button type="button" className={buttonClass} disabled={!page} onClick={() => setPage((value) => value - 1)}>
            Previous
          </button>
          <span className="px-2 py-1 text-xs font-medium text-slate-600">Page {page + 1}</span>
          <button
            type="button"
            className={buttonClass}
            disabled={(page + 1) * 25 >= (data?.total || 0)}
            onClick={() => setPage((value) => value + 1)}
          >
            Next
          </button>
        </div>
      </Card>
    </div>
  );
}
