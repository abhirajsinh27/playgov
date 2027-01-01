import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import Card from '../../components/Card';
import { inputClass, defaultDateFrom, defaultDateTo, PageTitle } from '../common';

export function AdminOverviewPage() {
  const [dateFrom, setDateFrom] = useState(defaultDateFrom);
  const [dateTo, setDateTo] = useState(defaultDateTo);
  const { data, isLoading, error } = useQuery({
    queryKey: ['admin-overview', dateFrom, dateTo],
    queryFn: () => api.get(`/api/v1/admin/overview?date_from=${dateFrom}&date_to=${dateTo}`),
  });
  const kpis = data?.kpis || {};
  const cards = [
    ['Active members', kpis.active_members ?? 0],
    ['Income', `₹${Number(kpis.income || 0).toLocaleString('en-IN')}`],
    ['Attendance', `${kpis.attendance_percentage ?? 0}%`],
    ['Pending applications', kpis.pending_applications ?? 0],
  ];
  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle title="Overview" subtitle="Complex performance for the selected date range." />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-xs font-semibold text-slate-700">From<input className={`${inputClass} mt-1`} type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} /></label>
        <label className="text-xs font-semibold text-slate-700">To<input className={`${inputClass} mt-1`} type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} /></label>
      </div>
      {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error.message}</p>}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map(([label, value]) => <Card key={label} className="border border-slate-200"><p className="text-xs font-bold uppercase tracking-wide text-slate-500">{label}</p><p className="mt-2 text-2xl font-extrabold text-slate-900">{value}</p></Card>)}
      </div>
      <Card title="Complexes" subtitle={`${data?.date_from || dateFrom} to ${data?.date_to || dateTo}`} className="border border-slate-200">
        {isLoading ? <p className="py-8 text-center text-sm text-slate-500">Loading overview…</p> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[850px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="p-3">Complex</th><th className="p-3">Members</th><th className="p-3">Income</th><th className="p-3">Attendance</th><th className="p-3">Pending</th><th className="p-3">Managers</th><th className="p-3">Warnings</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {(data?.by_facility || []).map((complex) => (
                  <tr key={complex.id} className="align-top hover:bg-slate-50">
                    <td className="p-3"><Link className="font-semibold text-blue-700 hover:underline" to={`/admin/reports?facility=${complex.id}`}>{complex.name}</Link></td>
                    <td className="p-3">{complex.members}</td>
                    <td className="p-3">₹{Number(complex.income).toLocaleString('en-IN')}</td>
                    <td className="p-3">{complex.attendance_percentage}%</td>
                    <td className="p-3">{complex.pending_applications}</td>
                    <td className="p-3">{complex.manager_count}</td>
                    <td className="p-3 text-xs text-amber-800">{complex.warnings.length ? complex.warnings.join('; ') : '—'}</td>
                  </tr>
                ))}
                {!data?.by_facility?.length && <tr><td className="p-5 text-center text-slate-500" colSpan={7}>No complexes found.</td></tr>}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
