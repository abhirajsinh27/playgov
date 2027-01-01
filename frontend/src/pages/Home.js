import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuthStore } from '../store/useAuthStore';
import { api } from '../services/api';
import Button from '../components/Button';
import Card from '../components/Card';
import {
  ArrowRight,
  Building2,
  CalendarCheck,
  CheckCircle2,
  FileCheck,
  MapPin,
  ShieldCheck,
  Sparkles,
  Trophy,
  Users,
} from 'lucide-react';

const workflowSteps = [
  {
    title: 'Select Complex & Sport',
    description: 'Browse world-class facilities like Sardar Patel Stadium or Sabarmati Riverfront and choose your discipline.',
    Icon: Building2,
    tone: 'bg-blue-50 text-blue-700 ring-blue-100',
  },
  {
    title: "Upload Doctor's Letter",
    description: "Upload your certified fitness clearance certificate (JPEG/PNG/PDF ≤ 2 MiB) directly in the app.",
    Icon: FileCheck,
    tone: 'bg-amber-50 text-amber-700 ring-amber-100',
  },
  {
    title: 'Complex Manager Clearance Review',
    description: 'Sports officers review the medical letter and grant instant digital membership approval.',
    Icon: ShieldCheck,
    tone: 'bg-violet-50 text-violet-700 ring-violet-100',
  },
  {
    title: 'Digital Check-in / Out',
    description: 'Log daily entry and exit timestamps with a single tap on your phone — no plastic badges required.',
    Icon: CalendarCheck,
    tone: 'bg-emerald-50 text-emerald-700 ring-emerald-100',
  },
];

export default function Home() {
  const { isAuthenticated } = useAuthStore();
  const { data: facilities = [] } = useQuery({
    queryKey: ['public-facilities'],
    queryFn: () => api.get('/api/v1/facilities/'),
  });

  return (
    <div className="relative isolate overflow-hidden bg-slate-50">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -left-40 top-16 h-96 w-96 rounded-full bg-blue-100/70 blur-3xl" />
        <div className="absolute -right-40 top-[34rem] h-96 w-96 rounded-full bg-indigo-100/60 blur-3xl" />
      </div>

      <div className="relative mx-auto max-w-7xl space-y-20 px-4 py-8 sm:px-6 sm:py-12 lg:px-8">
        <section className="relative isolate overflow-hidden rounded-[2rem] border border-slate-200 bg-white shadow-[0_30px_90px_-40px_rgba(15,23,42,0.3)]">
          <div aria-hidden="true" className="absolute inset-0 bg-gradient-to-br from-white via-white to-blue-50/80" />
          <div className="relative grid lg:grid-cols-[1.05fr_0.95fr]">
            <div className="flex flex-col justify-center px-6 py-12 sm:px-10 sm:py-16 lg:px-14">
              <div className="mb-6 inline-flex w-fit items-center gap-2 rounded-full border border-blue-100 bg-blue-50/80 px-3.5 py-2 text-xs font-bold tracking-wide text-blue-800">
                <Sparkles className="h-4 w-4 text-blue-600" />
                Ahmedabad Municipal Corporation Digital Sports Initiative
              </div>
              <h1 className="max-w-3xl text-4xl font-black leading-[1.08] tracking-tight text-slate-950 sm:text-5xl lg:text-[3.5rem]">
                PlayGov —
                <span className="mt-1 block bg-gradient-to-r from-blue-700 via-indigo-700 to-violet-700 bg-clip-text text-transparent">
                  Automated Sports Registration &amp; Digital Attendance
                </span>
              </h1>
              <p className="mt-6 max-w-2xl text-base leading-7 text-slate-600 sm:text-lg">
                Join government sports complexes across Ahmedabad, submit your medical fitness clearance, and view your attendance records. Complex managers record your entry at the facility.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link to="/facilities">
                  <Button size="lg" className="rounded-xl px-5 shadow-lg shadow-blue-600/20">
                    Explore Facilities &amp; Sports
                    <ArrowRight className="h-4 w-4" />
                  </Button>
                </Link>
                {isAuthenticated ? (
                  <Link to="/attendance">
                    <Button size="lg" variant="secondary" className="rounded-xl border-slate-200 bg-white px-5">
                      <CalendarCheck className="h-4 w-4" />
                      My Attendance
                    </Button>
                  </Link>
                ) : (
                  <Link to="/register">
                    <Button size="lg" variant="secondary" className="rounded-xl border-slate-200 bg-white px-5">
                      Register as Citizen
                    </Button>
                  </Link>
                )}
              </div>

              <div className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-3 border-t border-slate-200 pt-6 text-xs font-semibold text-slate-600">
                <span className="inline-flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Public sports complexes
                </span>
                <span className="inline-flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Digital registrations
                </span>
                <span className="inline-flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Attendance records
                </span>
              </div>
            </div>

            <aside aria-label="PlayGov service overview" className="relative flex min-h-[390px] items-center justify-center overflow-hidden bg-gradient-to-br from-slate-950 via-blue-950 to-indigo-900 p-6 sm:p-10">
              <div aria-hidden="true" className="absolute inset-0 bg-[radial-gradient(circle_at_20%_20%,rgba(96,165,250,0.26),transparent_35%),radial-gradient(circle_at_90%_80%,rgba(167,139,250,0.24),transparent_32%)]" />
              <div aria-hidden="true" className="absolute inset-0 opacity-[0.12] [background-image:linear-gradient(rgba(255,255,255,0.35)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.35)_1px,transparent_1px)] [background-size:34px_34px]" />

              <div className="relative w-full max-w-md rounded-[1.75rem] border border-white/15 bg-white/10 p-4 shadow-2xl shadow-black/30 backdrop-blur-xl sm:p-5">
                <div className="flex items-center justify-between border-b border-white/10 px-2 pb-4">
                  <div className="flex items-center gap-2.5">
                    <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500 text-white shadow-lg shadow-blue-500/30">
                      <Trophy className="h-5 w-5" />
                    </span>
                    <span>
                      <span className="block text-sm font-extrabold tracking-wide text-white">PlayGov</span>
                      <span className="block text-[10px] font-semibold uppercase tracking-[0.18em] text-blue-200">City sports access</span>
                    </span>
                  </div>
                  <span className="rounded-full border border-emerald-300/20 bg-emerald-300/10 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-emerald-200">
                    Gujarat
                  </span>
                </div>

                <div className="px-2 pb-4 pt-5">
                  <p className="text-xs font-bold uppercase tracking-[0.18em] text-blue-200">One connected experience</p>
                  <h2 className="mt-2 text-2xl font-extrabold tracking-tight text-white sm:text-3xl">
                    Find your place to play.
                  </h2>
                  <p className="mt-2 text-sm leading-6 text-blue-100/80">
                    Explore local complexes, apply for a sport, and keep up with your attendance.
                  </p>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded-2xl border border-white/10 bg-white/[0.08] p-4">
                    <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-400/15 text-blue-200">
                      <Building2 className="h-5 w-5" />
                    </span>
                    <p className="mt-3 text-sm font-bold text-white">Complexes &amp; sports</p>
                    <p className="mt-1 text-xs leading-5 text-blue-100/70">Browse facilities and discover available disciplines.</p>
                  </div>
                  <div className="rounded-2xl border border-white/10 bg-white/[0.08] p-4">
                    <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-400/15 text-violet-200">
                      <Users className="h-5 w-5" />
                    </span>
                    <p className="mt-3 text-sm font-bold text-white">Membership journey</p>
                    <p className="mt-1 text-xs leading-5 text-blue-100/70">Submit your application for complex manager review.</p>
                  </div>
                </div>

                <div className="mt-3 flex items-center gap-3 rounded-2xl border border-white/10 bg-slate-950/25 p-3.5">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-400/15 text-emerald-200">
                    <CalendarCheck className="h-5 w-5" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-bold text-white">Digital attendance</p>
                    <p className="mt-0.5 text-xs text-blue-100/70">View your attendance history in one place.</p>
                  </div>
                  <ArrowRight className="h-4 w-4 shrink-0 text-blue-200" />
                </div>
              </div>
            </aside>
          </div>
        </section>

        <section aria-labelledby="workflow-title">
          <div className="mx-auto mb-10 max-w-2xl text-center">
            <p className="text-xs font-extrabold uppercase tracking-[0.2em] text-blue-700">A clear path from start to sport</p>
            <h2 id="workflow-title" className="mt-3 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-4xl">
              100% Paperless Municipal Workflow
            </h2>
            <p className="mt-3 text-sm leading-6 text-slate-600 sm:text-base">
              From medical certification to manager-recorded facility entry, everything is digital and auditable.
            </p>
          </div>

          <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {workflowSteps.map(({ title, description, Icon, tone }, index) => (
              <li key={title} className="group relative rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition duration-200 hover:-translate-y-1 hover:border-blue-200 hover:shadow-xl hover:shadow-slate-200/60">
                <div className="flex items-start justify-between gap-3">
                  <span className={`flex h-12 w-12 items-center justify-center rounded-2xl ring-1 ${tone}`}>
                    <Icon className="h-5 w-5" />
                  </span>
                  <span className="text-3xl font-black leading-none text-slate-100 transition group-hover:text-blue-100">
                    0{index + 1}
                  </span>
                </div>
                <h3 className="mt-5 text-base font-bold leading-6 text-slate-900">{title}</h3>
                <p className="mt-2 text-xs leading-5 text-slate-500">{description}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="complexes-title">
          <div className="mb-7 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <p className="text-xs font-extrabold uppercase tracking-[0.2em] text-blue-700">Find a place to play</p>
              <h2 id="complexes-title" className="mt-2 text-2xl font-extrabold tracking-tight text-slate-950 sm:text-3xl">
                Municipal Sports Complexes
              </h2>
              <p className="mt-2 text-sm text-slate-500">Live complex and sport availability from PlayGov</p>
            </div>
            <Link to="/facilities" className="inline-flex w-fit items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-bold text-slate-700 shadow-sm transition hover:border-blue-200 hover:text-blue-700">
              View All Complexes
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          {facilities.length > 0 ? (
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {facilities.slice(0, 3).map((facility) => (
                <Card key={facility.id} hoverable className="group h-full overflow-hidden !rounded-2xl !border-slate-200 !p-0">
                  <div className="-m-6 flex h-full flex-col p-5">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-2.5 py-1 text-[10px] font-extrabold uppercase tracking-wide text-blue-700 ring-1 ring-blue-100">
                          <MapPin className="h-3 w-3" />
                          {(facility.address || 'Municipal complex').split(',')[0]}
                        </span>
                        <h3 className="mt-3 text-lg font-extrabold leading-6 text-slate-900">{facility.name}</h3>
                      </div>
                      {facility.capacity && (
                        <span className="shrink-0 rounded-xl bg-slate-50 px-2.5 py-1.5 text-[10px] font-bold text-slate-600 ring-1 ring-slate-200">
                          Cap: {facility.capacity}
                        </span>
                      )}
                    </div>

                    <p className="mt-3 line-clamp-2 min-h-10 text-xs leading-5 text-slate-500">
                      {facility.description || 'Government municipal sports complex.'}
                    </p>

                    <div className="mt-4 flex min-h-7 flex-wrap gap-1.5">
                      {(facility.sports || []).slice(0, 4).map((sport) => (
                        <span key={sport.id} className="rounded-lg bg-slate-100 px-2.5 py-1 text-[10px] font-semibold text-slate-600">
                          {sport.name}
                        </span>
                      ))}
                    </div>

                    <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-4">
                      <span className="text-xs font-semibold text-slate-500">Explore this complex</span>
                      <Link to="/facilities" aria-label={`View sports at ${facility.name}`} className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-slate-100 text-slate-700 transition group-hover:bg-blue-600 group-hover:text-white">
                        <ArrowRight className="h-4 w-4" />
                      </Link>
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          ) : (
            <Card className="border-dashed !border-slate-300 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
                <Building2 className="h-5 w-5" />
              </div>
              <p className="mt-3 text-sm font-semibold text-slate-700">
                Complexes will appear here after the system is started and demo data is seeded.
              </p>
            </Card>
          )}
        </section>

        <section className="relative isolate overflow-hidden rounded-[2rem] bg-gradient-to-br from-slate-950 via-blue-950 to-indigo-900 px-6 py-9 text-white shadow-xl shadow-blue-950/10 sm:px-10 sm:py-11">
          <div aria-hidden="true" className="absolute -right-16 -top-28 h-80 w-80 rounded-full border-[40px] border-white/[0.04]" />
          <div className="relative flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
            <div className="max-w-2xl">
              <p className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-[0.18em] text-blue-200">
                <Trophy className="h-4 w-4 text-amber-300" />
                Your next game starts here
              </p>
              <h2 className="mt-3 text-2xl font-extrabold tracking-tight sm:text-3xl">
                Ready to stay fit at Ahmedabad&apos;s top sports arenas?
              </h2>
              <p className="mt-2 text-sm text-blue-100/75">
                Get verified with your fitness letter in minutes.
              </p>
            </div>
            <Link to="/register-sport" className="shrink-0">
              <Button size="lg" className="w-full rounded-xl bg-blue-500 px-5 text-blue-900 shadow-none hover:bg-blue-50 sm:w-auto">
                Register for a Sport Now
                <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
          </div>
        </section>
      </div>
    </div>
  );
}
