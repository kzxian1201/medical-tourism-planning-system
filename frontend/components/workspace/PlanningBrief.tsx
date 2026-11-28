// frontend/components/workspace/PlanningBrief.tsx
// "Your requirements" (doc 06 §3): the profile details this plan was started with.
// Phase 4: a paper slip with a four-fact summary; the full list is a disclosure.
// Read-only here; editing goes through the existing Profile page. Health notes are
// never shown on the planning screen, only whether any are saved.
import React from 'react';
import Link from 'next/link';
import { CircleAlert } from 'lucide-react';

type Profile = Record<string, any> | null | undefined;

const fmtDate = (iso?: string) => {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return null;
  const d = new Date(`${iso}T00:00:00Z`);
  return Number.isNaN(d.getTime()) ? null : d.toLocaleDateString('en-MY', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
};

const nights = (from?: string, to?: string) => {
  if (!from || !to) return null;
  const n = Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
  return Number.isFinite(n) && n > 0 ? n : null;
};

const list = (v: unknown) => (Array.isArray(v) ? v.filter((x) => typeof x === 'string' && x.trim()) as string[] : []);

export const requirementsReady = (p: Profile) => !!(p && p.originCity && p.departureDate && p.returnDate);

const Missing: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <span className="inline-flex items-start gap-1.5 text-gw-incomplete-fg">
    <CircleAlert className="mt-1 h-4 w-4 shrink-0" aria-hidden />
    <span>{children}</span>
  </span>
);

const Row: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <div className="grid grid-cols-1 gap-0.5 py-2.5 sm:grid-cols-[11rem_minmax(0,1fr)] sm:gap-4">
    <dt className="text-body-s font-semibold text-gw-ink-soft">{label}</dt>
    <dd className="text-body-s text-gw-ink">{children}</dd>
  </div>
);

// A short fact for the slip's summary line: label above, value below; amber when missing.
const Fact: React.FC<{ label: string; value: React.ReactNode; missing?: boolean }> = ({ label, value, missing }) => (
  <div className="min-w-0">
    <dt className="text-caption text-gw-ink-soft">{label}</dt>
    <dd className={`text-body-s font-semibold [overflow-wrap:anywhere] ${missing ? 'text-gw-incomplete-fg' : 'text-gw-ink'}`}>{value}</dd>
  </div>
);

// "Your requirements" as a paper slip. Open before planning starts (it is the first thing
// to check); once the conversation starts it folds to its summary line so the current
// step leads, and the full list stays one click away.
const PlanningBrief: React.FC<{ profile: Profile; defaultOpen?: boolean }> = ({ profile, defaultOpen = true }) => {
  const p = profile || {};
  const dep = fmtDate(p.departureDate);
  const ret = fmtDate(p.returnDate);
  const treat = fmtDate(p.treatmentDate);
  const n = nights(p.departureDate, p.returnDate);
  const needs = [...list(p.dietaryNeeds), ...list(p.accessibilityNeeds)];
  const budget = Number(p.estimatedBudget);
  const hasBudget = Number.isFinite(budget) && budget > 0;
  const isMalaysian = typeof p.nationality === 'string' && /malaysia/i.test(p.nationality);

  return (
    <section aria-labelledby="brief-h" className="gw-paper relative px-5 py-4 sm:px-7 sm:py-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id="brief-h" className="font-display text-[26px] font-semibold leading-tight text-gw-ink">Your requirements</h2>
        <Link href="/profile" className="inline-flex min-h-[44px] items-center text-body-s font-semibold text-gw-rain underline-offset-4 hover:underline">
          Edit in profile
        </Link>
      </div>

      <dl className="mt-1 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
        <Fact label="From" value={p.originCity || 'Not set'} missing={!p.originCity} />
        <Fact label="Trip" value={dep && ret ? <span className="tabular">{dep} to {ret}</span> : 'Dates not set'} missing={!(dep && ret)} />
        <Fact label="Treatment date" value={treat ? <span className="tabular">{treat}</span> : 'Not set'} missing={!treat} />
        <Fact label="Budget" value={hasBudget ? <span className="tabular">USD {budget.toLocaleString('en-US')}</span> : 'Not set'} missing={!hasBudget} />
      </dl>

      <details className="gw-disclosure group mt-3 border-t border-gw-stone/70" open={defaultOpen}>
        <summary className="flex min-h-[44px] cursor-pointer items-center gap-2 text-body-s font-semibold text-gw-rain">
          <span className="group-open:hidden">Show all requirements</span>
          <span className="hidden group-open:inline">Hide details</span>
        </summary>
        <p className="text-body-s text-gw-ink-soft">These are the details this plan started with, taken from your profile.</p>
        <dl className="mt-2 divide-y divide-gw-stone/70">
          <Row label="Travelling from">
            {p.originCity ? p.originCity : <Missing>Not set. We need it to suggest travel.</Missing>}
          </Row>
          <Row label="Nationality">
            {p.nationality ? (
              <>{p.nationality}{!isMalaysian && <span className="block text-gw-ink-soft">We don&apos;t check visa rules, so please confirm entry requirements yourself.</span>}</>
            ) : <Missing>Not set</Missing>}
          </Row>
          <Row label="Trip dates">
            {dep && ret ? <span className="tabular">{dep} to {ret}{n ? ` (${n} nights)` : ''}</span> : <Missing>Dates not set</Missing>}
          </Row>
          <Row label="Treatment date">
            {treat ? (
              <span className="tabular">{treat}<span className="block font-normal text-gw-ink-soft">As entered in your profile</span></span>
            ) : <Missing>Not set. Without it, the recovery check stays incomplete.</Missing>}
          </Row>
          <Row label="Budget">
            {hasBudget ? (
              <span>
                <span className="tabular font-semibold">USD {budget.toLocaleString('en-US')}</span> (your estimate)
                <span className="block text-gw-ink-soft">If the first suggested treatment is more than 20% over this, planning pauses so you can review it.</span>
              </span>
            ) : <Missing>Not set</Missing>}
          </Row>
          <Row label="Needs">
            {needs.length > 0 ? (
              <span className="flex flex-wrap gap-1.5">
                {needs.map((x) => <span key={x} className="rounded-full border border-gw-decision/40 bg-gw-sagemist/50 px-2.5 py-0.5">{x}</span>)}
              </span>
            ) : <span className="text-gw-ink-soft">None added. Local transport and food suggestions are only made when you add one.</span>}
          </Row>
          {p.medicalPurpose && <Row label="Treatment or specialty">{p.medicalPurpose}</Row>}
          <Row label="Health notes">{p.medicalHistory ? 'Saved (not shown here)' : 'None saved'}</Row>
        </dl>
      </details>
    </section>
  );
};

export default PlanningBrief;
