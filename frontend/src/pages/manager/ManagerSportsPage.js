import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { api } from '../../services/api';
import Button from '../../components/Button';
import Card from '../../components/Card';
import Modal from '../../components/Modal';
import { inputClass, buttonClass, defaultDateFrom, defaultDateTo, PageTitle } from '../common';

export function ManagerSportsPage() {
  const [editingSport, setEditingSport] = useState(null);
  const [form, setForm] = useState(null);
  const [holidayForm, setHolidayForm] = useState({ date: '', reason: '' });
  const [dateFrom, setDateFrom] = useState(defaultDateFrom);
  const [dateTo, setDateTo] = useState(defaultDateTo);
  const queryClient = useQueryClient();
  const { data: complexes = [], isLoading } = useQuery({
    queryKey: ['manager-sports-complex'],
    queryFn: () => api.get('/api/v1/facilities/'),
  });
  const facility = complexes[0];
  const { data: feesSummary } = useQuery({
    queryKey: ['manager-complex-fees', dateFrom, dateTo],
    queryFn: () => api.get(`/api/v1/admin/manager/fees?date_from=${dateFrom}&date_to=${dateTo}`),
  });
  const { data: holidays = [] } = useQuery({
    queryKey: ['manager-holidays', facility?.id],
    queryFn: () => api.get(`/api/v1/facilities/holidays?facility_id=${facility.id}`),
    enabled: Boolean(facility?.id),
  });
  const updateMutation = useMutation({
    mutationFn: ({ facilityId, sportId, payload }) => api.patch(`/api/v1/facilities/${facilityId}/sports/${sportId}`, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['manager-sports-complex'] });
      queryClient.invalidateQueries({ queryKey: ['manager-header-complex'] });
      setEditingSport(null);
      setForm(null);
      toast.success('Sport settings saved.');
    },
    onError: (err) => toast.error(err.message || 'Could not save sport settings.'),
  });
  const addHoliday = useMutation({
    mutationFn: (payload) => api.post('/api/v1/facilities/holidays', { ...payload, facility_id: facility.id }),
    onSuccess: () => {
      setHolidayForm({ date: '', reason: '' });
      queryClient.invalidateQueries({ queryKey: ['manager-holidays'] });
    },
    onError: (err) => toast.error(err.message || 'Could not add holiday.'),
  });
  const removeHoliday = useMutation({
    mutationFn: (id) => api.delete(`/api/v1/facilities/holidays/${id}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['manager-holidays'] }),
    onError: (err) => toast.error(err.message || 'Could not delete holiday.'),
  });
  const openSportEditor = (sport) => {
    setEditingSport(sport);
    setForm({
      monthly_price: sport.monthly_price ?? '',
      start_time: sport.start_time?.slice(0, 5) || '',
      end_time: sport.end_time?.slice(0, 5) || '',
      operating_days: sport.operating_days || [0, 1, 2, 3, 4, 5],
      capacity: sport.capacity ?? '',
      is_temporarily_closed: Boolean(sport.is_temporarily_closed),
      closure_reason: sport.closure_reason || '',
    });
  };
  const saveSport = (event) => {
    event.preventDefault();
    if (!form || !facility || !editingSport) return;
    if (form.start_time >= form.end_time) {
      toast.error('The end time must be later than the start time.');
      return;
    }
    if (form.is_temporarily_closed && !form.closure_reason.trim()) {
      toast.error('A reason is required for a temporary closure.');
      return;
    }
    const changed = [
      Number(form.monthly_price) !== Number(editingSport.monthly_price),
      form.start_time !== editingSport.start_time?.slice(0, 5),
      form.end_time !== editingSport.end_time?.slice(0, 5),
      JSON.stringify([...form.operating_days].sort()) !== JSON.stringify([...(editingSport.operating_days || [])].sort()),
      Number(form.capacity || 0) !== Number(editingSport.capacity || 0),
      form.is_temporarily_closed !== Boolean(editingSport.is_temporarily_closed),
      form.closure_reason !== (editingSport.closure_reason || ''),
    ].some(Boolean);
    if (changed && editingSport.active_members_count > 0 && !window.confirm(`This change may affect ${editingSport.active_members_count} active member(s). Continue?`)) return;
    updateMutation.mutate({
      facilityId: facility.id,
      sportId: editingSport.id,
      payload: {
        monthly_price: Number(form.monthly_price),
        start_time: form.start_time,
        end_time: form.end_time,
        operating_days: form.operating_days,
        capacity: form.capacity === '' ? null : Number(form.capacity),
        is_temporarily_closed: form.is_temporarily_closed,
        closure_reason: form.is_temporarily_closed ? form.closure_reason.trim() : null,
      },
    });
  };
  const weekdayNames = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle title="Sports, fees & holidays" subtitle={facility?.name || 'Manage your complex’s fees, schedule, and closures.'} />
      <Card
        title="Complex fees & income"
        subtitle={`${feesSummary?.date_from || dateFrom} to ${feesSummary?.date_to || dateTo}`}
        className="border border-slate-200"
      >
        <div className="mb-4 grid gap-3 sm:grid-cols-4">
          <label className="text-xs font-semibold text-slate-700">
            From
            <input className={`${inputClass} mt-1`} type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} />
          </label>
          <label className="text-xs font-semibold text-slate-700">
            To
            <input className={`${inputClass} mt-1`} type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} />
          </label>
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-3">
            <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">Overall Fees Collected</p>
            <p className="mt-1 text-xl font-extrabold text-emerald-900">
              ₹{Number(feesSummary?.overall_income || 0).toLocaleString('en-IN')}
            </p>
          </div>
          <div className="rounded-xl border border-blue-200 bg-blue-50/60 p-3">
            <p className="text-[11px] font-bold uppercase tracking-wider text-blue-700">Paid Memberships</p>
            <p className="mt-1 text-xl font-extrabold text-blue-900">{feesSummary?.total_paid_registrations ?? 0}</p>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[540px] text-left text-xs">
            <thead className="bg-slate-50 uppercase text-slate-500">
              <tr>
                <th className="p-3">Sport</th>
                <th className="p-3">Monthly Fee</th>
                <th className="p-3">Paid Members</th>
                <th className="p-3">Fees Collected</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(feesSummary?.by_sport || []).map((row) => (
                <tr key={row.sport_id}>
                  <td className="p-3 font-semibold text-slate-800">{row.sport_name}</td>
                  <td className="p-3">₹{Number(row.monthly_price || 0).toLocaleString('en-IN')}</td>
                  <td className="p-3">{row.paid_count}</td>
                  <td className="p-3 font-semibold text-emerald-700">₹{Number(row.income || 0).toLocaleString('en-IN')}</td>
                </tr>
              ))}
              {!feesSummary?.by_sport?.length && (
                <tr><td className="p-4 text-center text-slate-500" colSpan={4}>No sports configured for this complex.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
      {isLoading ? <p className="py-12 text-center text-sm text-slate-500">Loading sports…</p> : (
        <div className="grid gap-4 md:grid-cols-2">
          {(facility?.sports || []).map((sport) => (
            <Card key={sport.id} title={sport.name} subtitle={`${sport.active_members_count || 0} seats used${sport.capacity ? ` of ${sport.capacity}` : ''}`} className="border border-slate-200">
              <p className="text-sm text-slate-600">₹{sport.monthly_price ?? '—'} / month</p>
              <p className="text-sm text-slate-600">{sport.start_time?.slice(0, 5) || 'No slot'}–{sport.end_time?.slice(0, 5) || '—'}</p>
              <p className="mt-1 text-xs text-slate-500">Operating: {(sport.operating_days || []).map((day) => weekdayNames[day]?.slice(0, 3)).join(', ') || 'Not set'}</p>
              {sport.is_temporarily_closed && <p className="mt-2 rounded-lg bg-rose-50 p-2 text-sm text-rose-800">Temporarily closed: {sport.closure_reason}</p>}
              <Button variant="outline" size="sm" className="mt-3" onClick={() => openSportEditor(sport)}>Edit schedule and settings</Button>
            </Card>
          ))}
        </div>
      )}
      <Card title="Upcoming holidays" className="border border-slate-200">
        <form className="grid gap-3 md:grid-cols-3" onSubmit={(event) => { event.preventDefault(); addHoliday.mutate(holidayForm); }}>
          <input className={inputClass} type="date" required value={holidayForm.date} onChange={(event) => setHolidayForm({ ...holidayForm, date: event.target.value })} />
          <input className={inputClass} required value={holidayForm.reason} onChange={(event) => setHolidayForm({ ...holidayForm, reason: event.target.value })} placeholder="Holiday reason" />
          <Button type="submit" loading={addHoliday.isPending}>Add holiday</Button>
        </form>
        <div className="mt-4 divide-y divide-slate-100">{holidays.filter((holiday) => holiday.date >= new Date().toISOString().slice(0, 10)).map((holiday) => <div key={holiday.id} className="flex items-center justify-between gap-3 py-3"><div><p className="font-semibold">{holiday.date} · {holiday.reason}</p><p className="text-xs text-slate-500">{holiday.facility_name || 'All complexes'}</p></div><button className={buttonClass} disabled={!holiday.facility_id} onClick={() => removeHoliday.mutate(holiday.id)}>Delete</button></div>)}</div>
      </Card>
      <Modal isOpen={Boolean(editingSport && form)} onClose={() => { setEditingSport(null); setForm(null); }} title={`Edit ${editingSport?.name || 'sport'}`}>
        {form && <form className="space-y-4" onSubmit={saveSport}>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm">Monthly price<input className={`${inputClass} mt-1`} type="number" step="0.01" min="0.01" required value={form.monthly_price} onChange={(event) => setForm({ ...form, monthly_price: event.target.value })} /></label>
            <label className="text-sm">Seat capacity<input className={`${inputClass} mt-1`} type="number" min="1" value={form.capacity} onChange={(event) => setForm({ ...form, capacity: event.target.value })} /></label>
            <label className="text-sm">Start time<input className={`${inputClass} mt-1`} type="time" required value={form.start_time} onChange={(event) => setForm({ ...form, start_time: event.target.value })} /></label>
            <label className="text-sm">End time<input className={`${inputClass} mt-1`} type="time" required value={form.end_time} onChange={(event) => setForm({ ...form, end_time: event.target.value })} /></label>
          </div>
          <fieldset><legend className="mb-2 text-sm font-semibold">Operating days</legend><div className="grid grid-cols-2 gap-2 sm:grid-cols-4">{weekdayNames.map((day, index) => <label key={day} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.operating_days.includes(index)} onChange={(event) => setForm({ ...form, operating_days: event.target.checked ? [...form.operating_days, index].sort() : form.operating_days.filter((item) => item !== index) })} />{day}</label>)}</div></fieldset>
          <label className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={form.is_temporarily_closed} onChange={(event) => setForm({ ...form, is_temporarily_closed: event.target.checked })} />Temporarily closed</label>
          {form.is_temporarily_closed && <label className="block text-sm">Closure reason<textarea className={`${inputClass} mt-1`} rows={2} required value={form.closure_reason} onChange={(event) => setForm({ ...form, closure_reason: event.target.value })} /></label>}
          <p className="text-xs text-slate-500">{editingSport.active_members_count || 0} active member(s) currently use this sport.</p>
          <Button type="submit" className="w-full" loading={updateMutation.isPending}>Save changes</Button>
        </form>}
      </Modal>
    </div>
  );
}
