import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import Card from '../components/Card';
import Button from '../components/Button';
import { formatOperatingDays } from '../components/AttendanceCalendar';
import {
  Building2,
  ChevronDown,
  ChevronUp,
  MapPin,
  Users,
  Trophy,
  ArrowRight,
  Activity,
  Search,
  Sparkles
} from 'lucide-react';

const formatPrice = (value) => {
  if (value === null || value === undefined || value === '') return 'Pricing not set';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0
  }).format(Number(value));
};

export default function FacilityList() {
  const [expandedId, setExpandedId] = useState(null);
  const [searchTerm, setSearchTerm] = useState('');

  const { data: facilities = [], isLoading, error } = useQuery({
    queryKey: ['public-facilities'],
    queryFn: () => api.get('/api/v1/facilities/'),
  });

  const toggleExpand = (id) => {
    setExpandedId(expandedId === id ? null : id);
  };

  const filteredFacilities = facilities.filter((fac) => {
    const term = searchTerm.toLowerCase();
    const matchesName = fac.name.toLowerCase().includes(term);
    const matchesAddress = fac.address?.toLowerCase().includes(term);
    const matchesSport = fac.sports?.some((s) => s.name.toLowerCase().includes(term));
    return matchesName || matchesAddress || matchesSport;
  });

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">
            Ahmedabad Sports Complexes
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Browse all public facilities, available sporting disciplines, and enroll online.
          </p>
        </div>

        {/* Search */}
        <div className="relative w-full sm:w-72">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search complex or sport..."
            className="w-full pl-10 pr-4 py-2 bg-white border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
          />
        </div>
      </div>

      {isLoading && (
        <div className="py-20 text-center">
          <div className="inline-block animate-spin rounded-full h-8 w-8 border-4 border-blue-600 border-t-transparent" />
          <p className="mt-3 text-sm text-slate-500">Loading sports facilities catalog...</p>
        </div>
      )}

      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-2xl text-rose-700 text-sm">
          Failed to load facilities. Please ensure backend is running.
        </div>
      )}

      {/* Facilities List */}
      <div className="space-y-5">
        {filteredFacilities.map((fac) => {
          const isExpanded = expandedId === fac.id;
          return (
            <Card
              key={fac.id}
              className="border border-slate-200/90 overflow-hidden hover:border-blue-200 transition-all"
            >
              {/* Complex Summary Banner */}
              <div
                onClick={() => toggleExpand(fac.id)}
                className="cursor-pointer flex flex-col md:flex-row md:items-center justify-between gap-4"
              >
                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 rounded-2xl bg-blue-50 text-blue-600 flex items-center justify-center shrink-0 border border-blue-100">
                    <Building2 className="w-6 h-6" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h2 className="text-xl font-bold text-slate-900">{fac.name}</h2>
                      <span className="text-xs px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 font-medium">
                        {fac.sports?.length || 0} Sports Available
                      </span>
                    </div>

                    <p className="text-xs text-slate-500 flex items-center gap-1.5 mt-1">
                      <MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                      {fac.address || 'Ahmedabad, Gujarat'}
                    </p>

                    <p className="text-xs text-slate-600 mt-2 max-w-3xl leading-relaxed">
                      {fac.description}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-3 shrink-0 self-end md:self-center">
                  {fac.capacity && (
                    <div className="text-right hidden sm:block">
                      <span className="text-[11px] uppercase tracking-wider text-slate-400 block font-semibold">
                        Capacity
                      </span>
                      <span className="text-sm font-bold text-slate-800">
                        {fac.capacity.toLocaleString()} Members
                      </span>
                    </div>
                  )}

                  <button
                    type="button"
                    className="p-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 transition"
                    aria-label="Toggle sports details"
                  >
                    {isExpanded ? <ChevronUp className="w-5 h-5" /> : <ChevronDown className="w-5 h-5" />}
                  </button>
                </div>
              </div>

              {/* Collapsed quick tags */}
              {!isExpanded && fac.sports && fac.sports.length > 0 && (
                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xs text-slate-400 font-medium">Offered:</span>
                    {fac.sports.map((sp) => (
                      <span
                        key={sp.id}
                        className="px-2.5 py-1 rounded-lg text-xs font-medium bg-blue-50 text-blue-700 border border-blue-100"
                      >
                        {sp.name}
                      </span>
                    ))}
                  </div>
                  <button
                    onClick={() => toggleExpand(fac.id)}
                    className="text-xs font-semibold text-blue-600 hover:text-blue-700 hover:underline"
                  >
                    Expand Sports Details & Registration
                  </button>
                </div>
              )}

              {/* Expanded Sports Catalog */}
              {isExpanded && (
                <div className="mt-6 pt-6 border-t border-slate-100 space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                      <Trophy className="w-4 h-4 text-blue-600" />
                      Sports Catalog & Facilities at this Center
                    </h3>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {fac.sports?.map((sport) => (
                      <div
                        key={sport.id}
                        className="p-4 rounded-xl border border-slate-200/80 bg-slate-50/50 hover:bg-white hover:shadow-sm hover:border-blue-200 transition-all flex flex-col justify-between"
                      >
                        <div>
                          <div className="flex items-center justify-between">
                            <h4 className="font-bold text-slate-900 text-base flex items-center gap-2">
                              <span className="w-2 h-2 rounded-full bg-blue-600" />
                              {sport.name}
                            </h4>
                            <span className="text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-100">
                              Active
                            </span>
                          </div>
                          <p className="text-xs text-slate-500 mt-1.5 leading-relaxed">
                            {sport.description || 'Professional training court conforming to municipal standards.'}
                          </p>
                          <div className="mt-3 flex flex-wrap gap-2">
                            <span className="px-2.5 py-1 rounded-lg text-xs font-bold bg-blue-50 text-blue-700 border border-blue-100">
                              {formatPrice(sport.monthly_price)} / month
                            </span>
                            {sport.start_time && sport.end_time && (
                              <span className="px-2.5 py-1 rounded-lg text-xs font-medium bg-slate-100 text-slate-700 border border-slate-200">
                                {sport.start_time.slice(0, 5)}–{sport.end_time.slice(0, 5)} IST
                              </span>
                            )}
                            <span className="px-2.5 py-1 rounded-lg text-xs font-medium bg-slate-100 text-slate-700 border border-slate-200">
                              {formatOperatingDays(sport.operating_days)}
                            </span>
                            {sport.capacity !== null && sport.capacity !== undefined && (
                              <span
                                className={`px-2.5 py-1 rounded-lg text-xs font-bold border ${
                                  sport.seats_left === 0
                                    ? 'bg-rose-50 text-rose-700 border-rose-200'
                                    : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                }`}
                              >
                                {sport.seats_left === 0 ? 'Full' : `${sport.seats_left} seats left`}
                              </span>
                            )}
                          </div>
                        </div>

                        <div className="mt-4 pt-3 border-t border-slate-200/60 flex items-center justify-between">
                          <span className="text-[11px] text-slate-400 font-medium">
                            Clearance letter required
                          </span>
                          <div className="flex items-center gap-2">
                            <Link
                              to={`/register-sport?facilityId=${fac.id}&sportId=${sport.id}`}
                            >
                              <Button size="sm" variant="primary">
                                Register
                                <ArrowRight className="w-3.5 h-3.5 ml-1" />
                              </Button>
                            </Link>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </Card>
          );
        })}

        {filteredFacilities.length === 0 && !isLoading && (
          <div className="py-16 text-center bg-white rounded-2xl border border-slate-200">
            <Trophy className="w-12 h-12 text-slate-300 mx-auto mb-3" />
            <h3 className="text-base font-bold text-slate-800">No sports complexes found</h3>
            <p className="text-xs text-slate-400 mt-1">Try searching for a different keyword or area.</p>
          </div>
        )}
      </div>
    </div>
  );
}
