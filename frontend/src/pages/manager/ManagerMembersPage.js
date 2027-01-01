import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Search } from 'lucide-react';
import { api } from '../../services/api';
import Card from '../../components/Card';
import { inputClass, buttonClass, formatDate, PageTitle } from '../common';

export function ManagerMembersPage() {
  const [search, setSearch] = useState('');
  const [sportId, setSportId] = useState('');
  const [memberStatus, setMemberStatus] = useState('');
  const [page, setPage] = useState(0);
  const { data: complexes = [] } = useQuery({ queryKey: ['manager-register-complex'], queryFn: () => api.get('/api/v1/facilities/') });
  const sports = complexes[0]?.sports || [];
  const { data } = useQuery({
    queryKey: ['manager-members', search, sportId, memberStatus, page],
    queryFn: () => {
      const params = new URLSearchParams({ offset: String(page * 25), limit: '25' });
      if (search) params.set('search', search);
      if (sportId) params.set('sport_id', sportId);
      if (memberStatus) params.set('status', memberStatus);
      return api.get(`/api/v1/registrations/manager/members?${params}`);
    },
  });
  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
      <PageTitle title="Members" subtitle="Search and filter paid memberships for your complex." />
      <div className="grid gap-3 md:grid-cols-3">
        <input className={inputClass} value={search} onChange={(event) => { setSearch(event.target.value); setPage(0); }} placeholder="Search member name or email" />
        <select className={inputClass} value={sportId} onChange={(event) => { setSportId(event.target.value); setPage(0); }}><option value="">All sports</option>{sports.map((sport) => <option key={sport.id} value={sport.id}>{sport.name}</option>)}</select>
        <select className={inputClass} value={memberStatus} onChange={(event) => { setMemberStatus(event.target.value); setPage(0); }}><option value="">All statuses</option><option value="active">Active</option><option value="expiring">Expiring in 7 days</option><option value="expired">Expired</option><option value="suspended">Suspended</option></select>
      </div>
      <Card title={`Members (${data?.total ?? 0})`} className="border border-slate-200">
        <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="p-3">Member</th><th className="p-3">Sport</th><th className="p-3">Status</th><th className="p-3">Expires</th><th className="p-3">Details</th></tr></thead><tbody className="divide-y divide-slate-100">{(data?.items || []).map((membership) => <tr key={membership.id}><td className="p-3"><p className="font-semibold">{membership.user?.full_name || membership.user?.email}</p><p className="text-xs text-slate-500">{membership.user?.email}</p></td><td className="p-3">{membership.sport?.name}</td><td className="p-3 capitalize">{membership.status === 'approved' && membership.membership_expires_at && new Date(membership.membership_expires_at) <= new Date() ? 'Expired' : membership.status}</td><td className="p-3">{formatDate(membership.membership_expires_at)}</td><td className="p-3"><Link className="font-semibold text-blue-700 hover:underline" to={`/manager/members/${membership.user_id}`}>View member</Link></td></tr>)}</tbody></table></div>
        <div className="mt-4 flex justify-end gap-2"><button className={buttonClass} disabled={page === 0} onClick={() => setPage((value) => value - 1)}>Previous</button><span className="px-2 py-1 text-xs">Page {page + 1}</span><button className={buttonClass} disabled={(page + 1) * 25 >= (data?.total || 0)} onClick={() => setPage((value) => value + 1)}>Next</button></div>
      </Card>
    </div>
  );
}
