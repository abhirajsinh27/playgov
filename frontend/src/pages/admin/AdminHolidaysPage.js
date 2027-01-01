import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { api } from '../../services/api';
import Button from '../../components/Button';
import Card from '../../components/Card';
import { inputClass, buttonClass, localDate, formatDate, PageTitle } from '../common';

export function AdminHolidaysPage() {
  const [form, setForm] = useState({ date: '', reason: '', facility_id: '' });
  const queryClient = useQueryClient();
  const { data: complexes = [] } = useQuery({
    queryKey: ['admin-facilities'],
    queryFn: () => api.get('/api/v1/facilities/'),
  });
  const { data: holidays = [], isLoading } = useQuery({
    queryKey: ['admin-holidays'],
    queryFn: () => api.get('/api/v1/facilities/holidays'),
  });
  const createMutation = useMutation({
    mutationFn: (payload) =>
      api.post('/api/v1/facilities/holidays', {
        ...payload,
        facility_id: payload.facility_id || null,
      }),
    onSuccess: () => {
      setForm({ date: '', reason: '', facility_id: '' });
      queryClient.invalidateQueries({ queryKey: ['admin-holidays'] });
      toast.success('Holiday added.');
    },
    onError: (err) => toast.error(err.message || 'Could not add holiday.'),
  });
  const deleteMutation = useMutation({
    mutationFn: (id) => api.delete(`/api/v1/facilities/holidays/${id}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-holidays'] });
      toast.success('Holiday removed.');
    },
    onError: (err) => toast.error(err.message || 'Could not delete holiday.'),
  });

  const todayStr = localDate(new Date());
  const upcomingHolidays = holidays.filter((holiday) => holiday.date >= todayStr);

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle title="Holidays" subtitle="Set a holiday for every complex or for a specific complex." />

      <Card title="Add a holiday" className="border border-slate-200">
        <form
          className="grid gap-4 sm:grid-cols-4 items-end"
          onSubmit={(event) => {
            event.preventDefault();
            createMutation.mutate(form);
          }}
        >
          <label className="text-xs font-semibold text-slate-700">
            Date
            <input
              className={`${inputClass} mt-1`}
              type="date"
              required
              value={form.date}
              onChange={(event) => setForm({ ...form, date: event.target.value })}
            />
          </label>
          <label className="text-xs font-semibold text-slate-700">
            Reason
            <input
              className={`${inputClass} mt-1`}
              required
              placeholder="e.g. Public Holiday"
              value={form.reason}
              onChange={(event) => setForm({ ...form, reason: event.target.value })}
            />
          </label>
          <label className="text-xs font-semibold text-slate-700">
            Complex
            <select
              className={`${inputClass} mt-1`}
              value={form.facility_id}
              onChange={(event) => setForm({ ...form, facility_id: event.target.value })}
            >
              <option value="">All complexes (Global)</option>
              {complexes.map((complex) => (
                <option key={complex.id} value={complex.id}>
                  {complex.name}
                </option>
              ))}
            </select>
          </label>
          <div>
            <Button type="submit" className="w-full sm:w-auto" loading={createMutation.isPending}>
              Add holiday
            </Button>
          </div>
        </form>
      </Card>

      <Card title={`Upcoming holidays (${upcomingHolidays.length})`} className="border border-slate-200">
        {isLoading ? (
          <p className="py-6 text-center text-sm text-slate-500">Loading holidays…</p>
        ) : upcomingHolidays.length === 0 ? (
          <p className="py-6 text-center text-sm text-slate-500">No upcoming holidays scheduled.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {upcomingHolidays.map((holiday) => (
              <div key={holiday.id} className="flex items-center justify-between gap-3 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-900">
                    {formatDate(holiday.date)} · {holiday.facility_name || 'All complexes (Global)'}
                  </p>
                  <p className="text-xs text-slate-500 mt-0.5">{holiday.reason}</p>
                </div>
                <button
                  type="button"
                  className={buttonClass}
                  disabled={deleteMutation.isPending}
                  onClick={() => deleteMutation.mutate(holiday.id)}
                >
                  Delete
                </button>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
