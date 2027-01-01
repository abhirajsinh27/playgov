import React, { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import Button from './Button';
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Lock,
  Minus,
  Sparkles,
  XCircle,
} from 'lucide-react';

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export function formatOperatingDays(days) {
  if (!Array.isArray(days) || days.length === 0) return 'Mon–Sat';
  const sorted = [...days].sort((a, b) => a - b);
  if (sorted.length === 7) return 'Daily (Mon–Sun)';
  if (JSON.stringify(sorted) === JSON.stringify([0, 1, 2, 3, 4, 5])) return 'Mon–Sat';
  if (JSON.stringify(sorted) === JSON.stringify([0, 1, 2, 3, 4])) return 'Mon–Fri';
  return sorted.map((d) => DAY_NAMES[d] || '').filter(Boolean).join(', ');
}

function formatMonthLabel(monthStr) {
  if (!monthStr) return '';
  const [y, m] = monthStr.split('-').map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString('en-IN', {
    month: 'long',
    year: 'numeric',
  });
}

const STATUS_META = {
  present: {
    label: 'Present',
    short: 'Present',
    cellClass: 'bg-emerald-50 border-emerald-200 text-emerald-900',
    badgeClass: 'bg-emerald-100 text-emerald-800 border-emerald-200',
    Icon: CheckCircle2,
  },
  absent: {
    label: 'Absent',
    short: 'Absent',
    cellClass: 'bg-rose-50 border-rose-200 text-rose-900',
    badgeClass: 'bg-rose-100 text-rose-800 border-rose-200',
    Icon: XCircle,
  },
  holiday: {
    label: 'Holiday',
    short: 'Holiday',
    cellClass: 'bg-amber-50 border-amber-200 text-amber-900',
    badgeClass: 'bg-amber-100 text-amber-800 border-amber-200',
    Icon: Sparkles,
  },
  closed: {
    label: 'Closed',
    short: 'Closed',
    cellClass: 'bg-slate-100 border-slate-200 text-slate-600',
    badgeClass: 'bg-slate-100 text-slate-700 border-slate-200',
    Icon: Lock,
  },
  today: {
    label: 'Today',
    short: 'Today',
    cellClass: 'bg-blue-50 border-blue-300 text-blue-900 ring-1 ring-blue-300',
    badgeClass: 'bg-blue-100 text-blue-800 border-blue-200',
    Icon: Clock,
  },
  upcoming: {
    label: 'Upcoming',
    short: 'Upcoming',
    cellClass: 'bg-white border-slate-200 text-slate-700',
    badgeClass: 'bg-white text-slate-700 border-slate-200',
    Icon: Calendar,
  },
  not_member: {
    label: 'Not a member',
    short: 'N/A',
    cellClass: 'bg-slate-50/50 border-slate-100 text-slate-400',
    badgeClass: 'bg-slate-50 text-slate-400 border-slate-200',
    Icon: Minus,
  },
};

export default function AttendanceCalendar({
  registrationId,
  endpoint = '/api/v1/attendance/my/monthly',
  showRenewBanner = true,
}) {
  const [selectedMonth, setSelectedMonth] = useState('');

  const { data, isLoading, error } = useQuery({
    queryKey: ['monthly-attendance', endpoint, registrationId, selectedMonth],
    queryFn: () => {
      const params = new URLSearchParams({ registration_id: registrationId });
      if (selectedMonth) params.set('month', selectedMonth);
      return api.get(`${endpoint}?${params.toString()}`);
    },
    enabled: Boolean(registrationId),
  });

  useEffect(() => {
    if (!data?.valid_months?.length) return;
    if (!selectedMonth && !data.valid_months.includes(data.month)) {
      setSelectedMonth(data.valid_months[data.valid_months.length - 1]);
    }
  }, [data, selectedMonth]);

  if (isLoading) {
    return (
      <div className="py-10 text-center text-xs text-slate-500">
        Loading monthly attendance calendar...
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="p-4 rounded-xl border border-rose-200 bg-rose-50 text-rose-800 text-xs">
        {error?.message || 'Unable to load monthly attendance calendar.'}
      </div>
    );
  }

  const validMonths = data.valid_months || [];
  const currentIdx = validMonths.indexOf(data.month);
  const canPrev = currentIdx > 0;
  const canNext = currentIdx >= 0 && currentIdx < validMonths.length - 1;

  const firstDayDate = data.days.length > 0 ? new Date(`${data.days[0].date}T00:00:00`) : null;
  const leadingEmpty = firstDayDate ? (firstDayDate.getDay() + 6) % 7 : 0; // Mon=0 .. Sun=6

  const startTime = data.start_time ? data.start_time.slice(0, 5) : null;
  const endTime = data.end_time ? data.end_time.slice(0, 5) : null;

  return (
    <div className="space-y-4">
      {showRenewBanner && data.is_expired && (
        <div className="p-3.5 rounded-xl border border-amber-300 bg-amber-50 text-amber-950 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
            <div>
              <p className="text-xs font-bold">Membership ended, renew</p>
              <p className="text-[11px] text-amber-800">
                Your {data.sport_name} membership expired on{' '}
                {data.membership_expires_at
                  ? new Date(data.membership_expires_at).toLocaleDateString('en-IN')
                  : 'record'}. Past months remain readable.
              </p>
            </div>
          </div>
          <Link to="/register-sport">
            <Button variant="primary" size="sm">Renew membership</Button>
          </Link>
        </div>
      )}

      {/* Sport header & month navigation */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h3 className="text-base font-bold text-slate-900">
            {data.sport_name} · <span className="font-medium text-slate-600">{data.facility_name}</span>
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            {startTime && endTime ? `${startTime}–${endTime} IST` : 'Slot not set'} ·{' '}
            Operating days: {formatOperatingDays(data.operating_days)}
          </p>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-center">
          <button
            type="button"
            disabled={!canPrev}
            onClick={() => canPrev && setSelectedMonth(validMonths[currentIdx - 1])}
            className="p-2 rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
            aria-label="Previous month"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <span className="text-sm font-bold text-slate-800 min-w-[130px] text-center">
            {formatMonthLabel(data.month)}
          </span>
          <button
            type="button"
            disabled={!canNext}
            onClick={() => canNext && setSelectedMonth(validMonths[currentIdx + 1])}
            className="p-2 rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
            aria-label="Next month"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Summary metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3 rounded-xl border border-slate-200 bg-white">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Scheduled Days</p>
          <p className="text-xl font-extrabold text-slate-900 mt-0.5">{data.summary.scheduled_days}</p>
        </div>
        <div className="p-3 rounded-xl border border-emerald-200 bg-emerald-50/50">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-emerald-700">Present</p>
          <p className="text-xl font-extrabold text-emerald-800 mt-0.5">{data.summary.present}</p>
        </div>
        <div className="p-3 rounded-xl border border-rose-200 bg-rose-50/50">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-rose-700">Absent</p>
          <p className="text-xl font-extrabold text-rose-800 mt-0.5">{data.summary.absent}</p>
        </div>
        <div className="p-3 rounded-xl border border-blue-200 bg-blue-50/50">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-blue-700">Attendance</p>
          <p className="text-xl font-extrabold text-blue-800 mt-0.5">{data.summary.percentage}%</p>
        </div>
      </div>

      {/* Legend */}
      <div className="flex flex-wrap gap-2">
        {Object.entries(STATUS_META).map(([key, meta]) => {
          const Icon = meta.Icon;
          return (
            <span
              key={key}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-semibold ${meta.badgeClass}`}
            >
              <Icon className="w-3.5 h-3.5" />
              {meta.label}
            </span>
          );
        })}
      </div>

      {/* Calendar grid */}
      <div className="overflow-x-auto">
        <div className="min-w-[560px]">
          <div className="grid grid-cols-7 gap-1.5 mb-1.5">
            {DAY_NAMES.map((day) => (
              <div key={day} className="text-center text-[11px] font-bold uppercase tracking-wider text-slate-500 py-1">
                {day}
              </div>
            ))}
          </div>
          <div className="grid grid-cols-7 gap-1.5">
            {Array.from({ length: leadingEmpty }).map((_, idx) => (
              <div key={`empty-${idx}`} className="h-20 rounded-xl bg-slate-50/40 border border-transparent" />
            ))}
            {data.days.map((day) => {
              const meta = STATUS_META[day.status] || STATUS_META.not_member;
              const Icon = meta.Icon;
              const dayNumber = Number(day.date.split('-')[2]);
              return (
                <div
                  key={day.date}
                  title={day.recorded_by_name ? `${meta.label} · Marked by ${day.recorded_by_name}` : (day.holiday_reason ? `${meta.label}: ${day.holiday_reason}` : meta.label)}
                  className={`h-20 rounded-xl border p-2 flex flex-col justify-between ${meta.cellClass}`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold">{dayNumber}</span>
                    <Icon className="w-3.5 h-3.5 shrink-0" />
                  </div>
                  <div>
                    <p className="text-[10px] font-semibold leading-tight truncate">{meta.short}</p>
                    {day.entry_time && (
                      <p className="text-[10px] opacity-80 leading-tight">{day.entry_time}</p>
                    )}
                    {day.recorded_by_name && (
                      <p className="text-[9px] opacity-80 leading-tight truncate">Marked by {day.recorded_by_name}</p>
                    )}
                    {day.holiday_reason && (
                      <p className="text-[10px] opacity-80 leading-tight truncate">{day.holiday_reason}</p>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
