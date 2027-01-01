import { useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import Card from '../../components/Card';
import { inputClass, defaultDateFrom, defaultDateTo, PageTitle } from '../common';

export function AdminPeriodReportsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const dateFrom = searchParams.get('date_from') || defaultDateFrom();
  const dateTo = searchParams.get('date_to') || defaultDateTo();
  const facilityId = searchParams.get('facility') || '';
  const sportId = searchParams.get('sport') || '';
  const { data: complexes = [] } = useQuery({
    queryKey: ['admin-period-report-complexes'],
    queryFn: () => api.get('/api/v1/facilities/'),
  });
  const sports = complexes.flatMap((complex) => (complex.sports || []).map((sport) => ({
    ...sport,
    facility_name: complex.name,
  })));
  const { data, isLoading, error } = useQuery({
    queryKey: ['admin-period-report', dateFrom, dateTo, facilityId, sportId],
    queryFn: () => {
      const params = new URLSearchParams({ date_from: dateFrom, date_to: dateTo });
      if (facilityId) params.set('facility_id', facilityId);
      if (sportId) params.set('sport_id', sportId);
      return api.get(`/api/v1/admin/overview?${params}`);
    },
  });
  const updateFilter = (key, value, defaultValue = '') => {
    setSearchParams((current) => {
      const next = new URLSearchParams(current);
      if (key === 'facility') next.delete('sport');
      if (!value || value === defaultValue) next.delete(key);
      else next.set(key, value);
      return next;
    }, { replace: true });
  };
  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle title="Period report" subtitle="Income, new memberships, renewals, attendance, and low-attendance members." />
      <div className="grid gap-3 sm:grid-cols-4">
        <label className="text-sm font-semibold text-slate-700">From<input className={`${inputClass} mt-1`} type="date" value={dateFrom} onChange={(event) => updateFilter('date_from', event.target.value, defaultDateFrom())} /></label>
        <label className="text-sm font-semibold text-slate-700">To<input className={`${inputClass} mt-1`} type="date" value={dateTo} onChange={(event) => updateFilter('date_to', event.target.value, defaultDateTo())} /></label>
        <label className="text-sm font-semibold text-slate-700">Complex<select className={`${inputClass} mt-1`} value={facilityId} onChange={(event) => updateFilter('facility', event.target.value)}><option value="">All complexes</option>{complexes.map((complex) => <option key={complex.id} value={complex.id}>{complex.name}</option>)}</select></label>
        <label className="text-sm font-semibold text-slate-700">Sport<select className={`${inputClass} mt-1`} value={sportId} onChange={(event) => updateFilter('sport', event.target.value)}><option value="">All sports</option>{sports.filter((sport) => !facilityId || sport.facility_id === facilityId).map((sport) => <option key={sport.id} value={sport.id}>{sport.facility_name} · {sport.name}</option>)}</select></label>
      </div>
      {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error.message}</p>}
      <Card title={`By complex · ${data?.date_from || dateFrom} to ${data?.date_to || dateTo}`} className="border border-slate-200">
        {isLoading ? <p className="py-6 text-center text-sm text-slate-500">Loading report…</p> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[980px] text-left text-xs"><thead className="bg-slate-50 uppercase text-slate-500"><tr><th className="p-3">Complex</th><th className="p-3">Income</th><th className="p-3">New members</th><th className="p-3">Renewals</th><th className="p-3">Attendance</th><th className="p-3">Low attendance</th></tr></thead><tbody className="divide-y divide-slate-100">{(data?.by_facility || []).map((row) => <tr key={row.id}><td className="p-3 font-semibold">{row.name}</td><td className="p-3">₹{Number(row.income).toLocaleString('en-IN')}</td><td className="p-3">{row.new_members}</td><td className="p-3">{row.renewals}</td><td className="p-3">{row.attendance_percentage}%</td><td className="p-3">{row.low_attendance_members}</td></tr>)}</tbody></table></div>
        )}
      </Card>
      <Card title="By sport" className="border border-slate-200">
        <div className="overflow-x-auto"><table className="w-full min-w-[980px] text-left text-xs"><thead className="bg-slate-50 uppercase text-slate-500"><tr><th className="p-3">Complex</th><th className="p-3">Sport</th><th className="p-3">Income</th><th className="p-3">New members</th><th className="p-3">Renewals</th><th className="p-3">Attendance</th><th className="p-3">Low attendance</th></tr></thead><tbody className="divide-y divide-slate-100">{(data?.by_sport || []).map((row) => <tr key={row.id}><td className="p-3">{row.facility_name}</td><td className="p-3 font-semibold">{row.name}</td><td className="p-3">₹{Number(row.income).toLocaleString('en-IN')}</td><td className="p-3">{row.new_members}</td><td className="p-3">{row.renewals}</td><td className="p-3">{row.attendance_percentage}%</td><td className="p-3">{row.low_attendance_members}</td></tr>)}</tbody></table></div>
      </Card>
    </div>
  );
}
