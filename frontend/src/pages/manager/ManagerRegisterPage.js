import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Printer } from 'lucide-react';
import { api } from '../../services/api';
import Button from '../../components/Button';
import { inputClass, todayMonth, PageTitle } from '../common';

export function ManagerRegisterPage() {
  const [sportId, setSportId] = useState('');
  const [month, setMonth] = useState(todayMonth);
  const { data: complexes = [] } = useQuery({
    queryKey: ['manager-register-complex'],
    queryFn: () => api.get('/api/v1/facilities/'),
  });
  const sports = complexes[0]?.sports || [];
  const selectedSportId = sportId || sports[0]?.id || '';
  const { data, isLoading, error } = useQuery({
    queryKey: ['manager-attendance-register', selectedSportId, month],
    queryFn: () => api.get(`/api/v1/attendance/register?sport_id=${selectedSportId}&month=${month}`),
    enabled: Boolean(selectedSportId && month),
  });
  const days = month && /^\d{4}-\d{2}$/.test(month)
    ? Array.from(
      { length: new Date(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 0).getDate() },
      (_, index) => ({ date: `${month}-${String(index + 1).padStart(2, '0')}` }),
    )
    : [];

  return (
    <div className="manager-register mx-auto max-w-full space-y-6 px-4 py-8 sm:px-6">
      <PageTitle
        title="Monthly attendance register"
        subtitle="Present, absent, holiday, closed, and not-a-member days use the citizen attendance calendar rules."
        action={<Button variant="outline" onClick={() => window.print()}><Printer className="mr-2 h-4 w-4" />Print</Button>}
      />
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <label className="block text-sm font-semibold text-slate-700">
          Sport
          <select className={`${inputClass} mt-1 min-w-56`} value={selectedSportId} onChange={(event) => setSportId(event.target.value)}>
            {sports.map((sport) => <option key={sport.id} value={sport.id}>{sport.name}</option>)}
          </select>
        </label>
        <label className="block text-sm font-semibold text-slate-700">
          Month
          <input type="month" className={`${inputClass} mt-1`} value={month} onChange={(event) => setMonth(event.target.value)} />
        </label>
      </div>
      {error && <p className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error.message}</p>}
      {isLoading ? <p className="py-12 text-center text-sm text-slate-500">Loading register…</p> : data && (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
          <table className="w-full min-w-max border-collapse text-xs">
            <thead className="sticky top-16 z-10 bg-slate-100 text-slate-600">
              <tr>
                <th className="sticky left-0 z-20 min-w-48 bg-slate-100 p-2 text-left">Member</th>
                {days.map((day) => <th key={day.date} className="min-w-16 border-l border-slate-200 p-2">{Number(day.date.slice(-2))}<span className="block text-[9px]">{new Date(`${day.date}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'short' })}</span></th>)}
                <th className="min-w-20 border-l border-slate-200 p-2">Present</th>
                <th className="min-w-20 border-l border-slate-200 p-2">Percent</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.rows.map((row) => {
                const lowAttendance = row.summary.scheduled_days > 0 && row.summary.percentage < 50;
                return (
                  <tr key={row.registration_id} className={lowAttendance ? 'bg-rose-50' : ''}>
                    <th className={`sticky left-0 bg-inherit p-2 text-left font-semibold ${lowAttendance ? 'text-rose-800' : 'text-slate-800'}`}>
                      {row.full_name || 'Member'}{lowAttendance && <span className="mt-1 block text-[10px] font-bold text-rose-700">Low attendance</span>}
                    </th>
                    {row.days.map((day) => (
                      <td key={`${row.registration_id}-${day.date}`} title={day.recorded_by_name ? `Marked by ${day.recorded_by_name}` : (day.holiday_reason || day.status)} className={`border-l border-slate-100 p-2 text-center font-medium ${day.status === 'present' ? 'bg-emerald-50 text-emerald-800' : day.status === 'absent' ? 'bg-rose-50 text-rose-800' : day.status === 'holiday' ? 'bg-amber-50 text-amber-800' : day.status === 'closed' ? 'bg-slate-100 text-slate-600' : 'text-slate-400'}`}>
                        {day.status === 'present' ? 'P' : day.status === 'absent' ? 'A' : day.status === 'holiday' ? 'H' : day.status === 'closed' ? 'C' : '—'}
                      </td>
                    ))}
                    <td className="border-l border-slate-100 p-2 text-center">{row.summary.present}</td>
                    <td className="border-l border-slate-100 p-2 text-center">{row.summary.percentage}%</td>
                  </tr>
                );
              })}
              {data.rows.length === 0 && <tr><td className="p-6 text-center text-slate-500" colSpan={days.length + 3}>No paid memberships overlap this month.</td></tr>}
            </tbody>
          </table>
          <p className="p-3 text-xs text-slate-500">P Present · A Absent · H Holiday · C Closed · — Not counted or not a member</p>
        </div>
      )}
    </div>
  );
}
