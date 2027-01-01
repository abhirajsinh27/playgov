import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import Card from '../../components/Card';
import { inputClass, buttonClass, PageTitle } from '../common';

export function AdminAuditPage() {
  const [action, setAction] = useState('');
  const [actor, setActor] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [offset, setOffset] = useState(0);
  const { data, isLoading } = useQuery({
    queryKey: ['admin-audit', action, actor, from, to, offset],
    queryFn: () => {
      const params = new URLSearchParams({ offset: String(offset), limit: '50' });
      if (action) params.set('action', action);
      if (actor) params.set('actor_id', actor);
      if (from) params.set('date_from', from);
      if (to) params.set('date_to', to);
      return api.get(`/api/v1/admin/audit-logs?${params}`);
    },
  });
  const readable = (item) => {
    const actorName = item.actor?.full_name || item.actor?.email || 'System';
    const person = item.member_name || 'a member';
    if (item.action === 'attendance_manual_entry') {
      return `${actorName} (${item.facility_name || 'complex'}) marked ${person} present manually. Reason: ${item.metadata?.reason || '—'}`;
    }
    if (item.action === 'attendance_undo') {
      return `${actorName} (${item.facility_name || 'complex'}) undid ${person}’s attendance entry. Reason: ${item.metadata?.reason || '—'}`;
    }
    return `${actorName} · ${item.action.replaceAll('_', ' ')}${item.facility_name ? ` at ${item.facility_name}` : ''}`;
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle title="Audit log" subtitle="Search security and operational actions by type, actor, and date range." />

      <div className="grid gap-3 sm:grid-cols-4">
        <label className="text-xs font-semibold text-slate-700">
          Action
          <input
            className={`${inputClass} mt-1`}
            value={action}
            onChange={(event) => {
              setAction(event.target.value);
              setOffset(0);
            }}
            placeholder="e.g. login_success"
          />
        </label>
        <label className="text-xs font-semibold text-slate-700">
          Actor User ID
          <input
            className={`${inputClass} mt-1`}
            value={actor}
            onChange={(event) => {
              setActor(event.target.value);
              setOffset(0);
            }}
            placeholder="UUID"
          />
        </label>
        <label className="text-xs font-semibold text-slate-700">
          From
          <input
            className={`${inputClass} mt-1`}
            type="date"
            value={from}
            onChange={(event) => {
              setFrom(event.target.value);
              setOffset(0);
            }}
          />
        </label>
        <label className="text-xs font-semibold text-slate-700">
          To
          <input
            className={`${inputClass} mt-1`}
            type="date"
            value={to}
            onChange={(event) => {
              setTo(event.target.value);
              setOffset(0);
            }}
          />
        </label>
      </div>

      <Card title={`Audit entries (${data?.total || 0})`} className="border border-slate-200">
        {isLoading ? (
          <p className="py-8 text-center text-sm text-slate-500">Loading audit entries…</p>
        ) : !data?.items?.length ? (
          <p className="py-8 text-center text-sm text-slate-500">No audit entries match your filters.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {(data?.items || []).map((item) => (
              <article key={item.id} className="py-3">
                <p className="text-sm font-medium text-slate-900">{readable(item)}</p>
                <p className="mt-1 text-xs text-slate-500">
                  {new Date(item.created_at).toLocaleString('en-IN')} · {item.action}
                </p>
              </article>
            ))}
          </div>
        )}
        <div className="mt-4 flex items-center justify-end gap-2">
          <button
            type="button"
            className={buttonClass}
            disabled={offset === 0}
            onClick={() => setOffset((value) => Math.max(0, value - 50))}
          >
            Previous
          </button>
          <span className="px-2 py-1 text-xs font-medium text-slate-600">
            Page {Math.floor(offset / 50) + 1}
          </span>
          <button
            type="button"
            className={buttonClass}
            disabled={!data || offset + data.limit >= data.total}
            onClick={() => setOffset((value) => value + 50)}
          >
            Next
          </button>
        </div>
      </Card>
    </div>
  );
}
