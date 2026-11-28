// frontend/components/displays/FinalizedPlanDisplay.tsx
// The Final Travel Plan as a paper document (doc 07 §6). Section order is a contract:
// "Before you rely on this plan" -> Trip-date recovery check -> "Medical Procedure"
// (the UI-claims test reads the recovery box up to that heading; E04 TC-24/25).
// All wording and status logic comes from lib/planView.ts; nothing is computed here.
import React from 'react';
import { Stethoscope, BedDouble, Plane, MapPinned, Wallet, Printer, ListChecks, ArrowRight } from 'lucide-react';
import Button from '../ui/Button';
import StatusBadge, { type StatusTone } from '../ui/StatusBadge';
import {
  toPlanView, MEDICAL_CONFIRM_NOTE, PLANNING_DISCLAIMER, PLAN_NOT_SAVED_NOTE, PRODUCT_NAME, PLANNER_ESTIMATE_LABEL,
  type RecoveryStatus,
} from '../../lib/planView';
import { formatListedTime, isBareLocalTime } from '../../lib/listedTime';

// Logistics in a plan are suggestions: nothing is booked or confirmed by GoWell MY.
const NOT_BOOKED = 'Included in plan · not booked';
const NOT_INCLUDED = 'Not included';

// E-3: one look per recovery outcome, so PASS, BLOCK and INCOMPLETE are never confused.
const RECOVERY_TONE: Record<RecoveryStatus, StatusTone> = {
  pass: 'pass',
  block: 'block',
  incomplete: 'incomplete',
  not_checked: 'info',
};
const RECOVERY_BORDER: Record<RecoveryStatus, string> = {
  pass: 'border-gw-pass-fg/40',
  block: 'border-gw-block-fg/40',
  incomplete: 'border-gw-incomplete-fg/50',
  not_checked: 'border-gw-stone',
};

// E-5B B1: where a flight, hotel or logistics detail comes from (synthetic demo data).
const ItemSources: React.FC<{ kind: string; rows: { label: string; value: string }[] }> = ({ kind, rows }) =>
  rows.length === 0 ? null : (
    <dl data-sources={kind} className="mt-3 space-y-0.5 text-body-s text-gw-ink-soft">
      {rows.map((s) => (
        <div key={s.label}><dt className="inline font-semibold text-gw-ink">{s.label}:</dt> <dd className="inline">{s.value}</dd></div>
      ))}
    </dl>
  );

// Phase 4: sections are set on the paper itself, divided by rules, not boxed.
const SectionTitle: React.FC<{ icon: React.ReactNode; children: React.ReactNode }> = ({ icon, children }) => (
  <h3 className="flex items-center gap-2 font-display text-[26px] font-semibold leading-tight text-gw-ink">
    <span className="shrink-0 text-gw-rain">{icon}</span>
    {children}
  </h3>
);

const order = (i: number) => ({ '--i': i } as React.CSSProperties);

const Field: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <div>
    <p className="text-body-s font-semibold text-gw-ink-soft">{label}</p>
    <div className="text-body text-gw-ink">{children}</div>
  </div>
);

interface FinalizedPlanProps {
  // A FinalProposal from the backend, or a plan saved in the older format.
  plan: unknown;
  onReset: () => void;
  onAddToFavorites?: () => void;
  onEditPlan?: () => void;
}

const FinalizedPlanDisplay: React.FC<FinalizedPlanProps> = ({ plan, onReset, onAddToFavorites }) => {
  const view = toPlanView(plan);
  if (!view) return null;

  const renderArray = (arr?: string[]) => (!arr || arr.length === 0 ? 'Not specified' : arr.join(', '));
  const { medical: med, flight, hotel: acc, logistics: log, budget, recovery } = view;
  const tone = RECOVERY_TONE[recovery.status];

  const followUps = [
    'Your hospital: check the treatment, price, recovery time and availability before you travel.',
    'Your doctor: ask how long you need to recover before travelling.',
    ...(recovery.passed ? [] : ['Your profile: add or correct the treatment date and trip dates so the recovery check can be completed.']),
    ...(budget && !budget.complete ? ["Your budget: some costs aren't known yet. See the budget estimate above."] : []),
  ];

  return (
    <article data-print-root className="gw-paper gw-stagger mx-auto w-full max-w-[960px] px-5 py-8 sm:px-12 sm:py-14">
      {/* Cover */}
      <div style={order(0)} className="flex flex-col gap-6 border-b-2 border-gw-ink/80 pb-8 md:flex-row md:items-end md:justify-between">
        <div className="min-w-0">
          <h2 className="font-display text-display-l font-medium text-gw-ink">
            {view.title || `Your ${PRODUCT_NAME} Plan`}
          </h2>
          <p className="mt-2 text-body-s font-semibold text-gw-ink-soft">Status: {view.statusLabel}</p>
        </div>
        <div className="shrink-0 border-gw-stone md:border-l md:pl-8 md:text-right">
          {budget ? (
            <>
              <h3 className="text-body-s font-semibold text-gw-ink-soft">{budget.headlineLabel}</h3>
              <p className="tabular mt-1 font-display text-[40px] font-semibold leading-none text-gw-ink">{budget.headline}</p>
              <p data-budget-status={budget.complete ? 'complete' : 'not-complete'}
                 className={`mt-1 text-body-s font-semibold ${budget.complete ? 'text-gw-pass-fg' : 'text-gw-incomplete-fg'}`}>
                {budget.statusLabel}
              </p>
            </>
          ) : (
            <>
              <h3 className="text-body-s font-semibold text-gw-ink-soft">Total Estimated Budget</h3>
              <p className="tabular mt-1 font-display text-[40px] font-semibold leading-none text-gw-ink">{view.total}</p>
            </>
          )}
        </div>
      </div>

      {/* WS-D: always shown. Planning information only; the plan is kept in this tab only. */}
      <section style={order(1)} aria-label="Before you rely on this plan" className="mt-8">
        <div data-plan-disclaimer className="rounded-r-surface border-l-4 border-gw-info-fg/60 bg-gw-info-bg/80 px-5 py-4 text-body text-gw-ink">
          <p className="mb-1 font-semibold text-gw-info-fg">Before you rely on this plan</p>
          <p>{PLANNING_DISCLAIMER}</p>
          <p data-plan-not-saved className="mt-1">{PLAN_NOT_SAVED_NOTE}</p>
        </div>
        {view.demoNotice && (
          <div data-demo-notice className="mt-3 rounded-r-surface border-l-4 border-gw-incomplete-fg/60 bg-gw-incomplete-bg/80 px-5 py-3 text-body font-semibold text-gw-incomplete-fg">
            {view.demoNotice}
          </div>
        )}
      </section>

      {/* E-3: always shown, "Recovery not checked" when the plan has no check. */}
      <div data-recovery-status={recovery.status}
           className={`mt-8 rounded-surface border border-l-4 bg-gw-rice/80 p-5 sm:p-6 ${RECOVERY_BORDER[recovery.status]}`}
           style={order(2)}>
        <div className="mb-4 flex flex-col justify-between gap-3 border-b border-gw-stone/70 pb-4 md:flex-row md:items-center">
          <h3 className="font-display text-[26px] font-semibold leading-tight text-gw-ink">Trip-date recovery check</h3>
          <StatusBadge tone={tone}>{recovery.statusLabel}</StatusBadge>
        </div>
        {recovery.notPassedNote && (
          <p data-recovery-not-passed className="mb-2 text-body font-semibold text-gw-incomplete-fg">{recovery.notPassedNote}</p>
        )}
        {recovery.summary && <p className="mb-4 text-body text-gw-ink">{recovery.summary}</p>}
        {recovery.rows.length > 0 && (
          <dl className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {recovery.rows.map((row) => (
              <div key={row.label} className="border-l-2 border-gw-stone pl-3">
                <dt className="text-body-s text-gw-ink-soft">{row.label}</dt>
                <dd className="tabular mt-1 font-semibold text-gw-ink">{row.value}</dd>
              </div>
            ))}
          </dl>
        )}
        {recovery.missing.length > 0 && (
          <div className="mb-4">
            <p className="text-body-s font-semibold text-gw-incomplete-fg">Missing information:</p>
            <ul className="ml-5 list-disc text-body-s text-gw-ink">
              {recovery.missing.map((gap) => <li key={gap}>{gap}</li>)}
            </ul>
          </div>
        )}
        {recovery.basis && <p className="mb-1 text-body-s text-gw-ink-soft">{recovery.basis}</p>}
        <p className="text-body-s text-gw-ink-soft">{recovery.disclaimer}</p>
      </div>

      <div style={order(3)} className="mt-10 grid grid-cols-1 gap-10">
        <section>
          <SectionTitle icon={<Stethoscope className="h-5 w-5" aria-hidden />}>Medical Procedure</SectionTitle>
          <div className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-2">
            <Field label="Facility">{med?.facility || 'N/A'}</Field>
            <Field label="Treatment">{med?.treatment || 'N/A'}</Field>
            <Field label="Estimated Cost"><span className="tabular">{med?.cost || 'N/A'}</span></Field>
            <Field label={PLANNER_ESTIMATE_LABEL}>{med?.recovery || 'N/A'}</Field>
          </div>
          {med && med.sources.length > 0 && (
            <div data-sources="medical" className="mt-5 border-t border-gw-stone/70 pt-4">
              <p className="mb-1 text-body-s font-semibold text-gw-ink-soft">Sources</p>
              <dl className="space-y-0.5 text-body-s text-gw-ink-soft">
                {med.sources.map((s) => (
                  <div key={s.label}><dt className="inline font-semibold text-gw-ink">{s.label}:</dt> <dd className="inline">{s.value}</dd></div>
                ))}
              </dl>
              <p className="mt-2 text-body-s text-gw-ink-soft">{MEDICAL_CONFIRM_NOTE}</p>
            </div>
          )}
        </section>

        <div className="grid grid-cols-1 gap-8 border-t border-gw-stone/70 pt-8 lg:grid-cols-3 lg:gap-0 lg:divide-x lg:divide-gw-stone/70">
          <section className="lg:pr-7">
            <SectionTitle icon={<BedDouble className="h-5 w-5" aria-hidden />}>Accommodation</SectionTitle>
            {acc ? (
              <div className="mt-4 space-y-3">
                <p className="text-h3 font-semibold text-gw-ink">{acc.name}</p>
                <p className="text-body-s text-gw-ink-soft">{acc.location}</p>
                <p className="inline-block rounded-full border border-gw-stone px-2.5 py-0.5 text-body-s text-gw-ink">{acc.type || 'Room type to confirm'}</p>
                <div className="flex justify-between gap-4 border-t border-gw-stone/70 pt-3">
                  <Field label="Check-in"><span className="tabular">{acc.checkIn}</span></Field>
                  <Field label="Check-out"><span className="tabular">{acc.checkOut}</span></Field>
                </div>
                <ItemSources kind="hotel" rows={acc.sources} />
              </div>
            ) : (
              <p className="mt-4 text-body-s text-gw-ink-soft">No hotel selected.</p>
            )}
          </section>

          <section className="lg:px-7">
            <SectionTitle icon={<Plane className="h-5 w-5" aria-hidden />}>Flight Details</SectionTitle>
            {flight ? (
              <div className="mt-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-h3 font-semibold text-gw-ink">{flight.airline}</p>
                  <p className="tabular text-body-s text-gw-ink-soft">{flight.reference}</p>
                </div>
                <div className="flex items-center gap-3">
                  <div>
                    <p className="tabular text-h2 font-semibold text-gw-ink">{flight.from}</p>
                    <p className="tabular text-body-s text-gw-ink-soft">{formatListedTime(flight.departure)}</p>
                  </div>
                  <ArrowRight className="h-5 w-5 shrink-0 text-gw-rain" aria-hidden />
                  <div>
                    <p className="tabular text-h2 font-semibold text-gw-ink">{flight.to}</p>
                    <p className="tabular text-body-s text-gw-ink-soft">{formatListedTime(flight.arrival)}</p>
                  </div>
                </div>
                {(isBareLocalTime(flight.departure) || isBareLocalTime(flight.arrival)) && (
                  <p className="text-caption text-gw-ink-soft">Times as listed by the flight search. The time zone isn&apos;t stated.</p>
                )}
                <ItemSources kind="flight" rows={flight.sources} />
              </div>
            ) : (
              <p className="mt-4 text-body-s text-gw-ink-soft">No flight selected.</p>
            )}
          </section>

          <section className="lg:pl-7">
            <SectionTitle icon={<MapPinned className="h-5 w-5" aria-hidden />}>Local Logistics</SectionTitle>
            <p className="mt-3 text-body-s text-gw-ink-soft">{PRODUCT_NAME} suggests options only; it does not book or confirm these services.</p>
            <div className="mt-4 grid grid-cols-2 gap-4">
              {/* A suggestion in the plan is not a booking (Stage 0 DB-2, C1 P1-1). */}
              <Field label="Airport Pickup">{log.pickup ? NOT_BOOKED : NOT_INCLUDED}</Field>
              <Field label="SIM Card">{log.simCard ? NOT_BOOKED : NOT_INCLUDED}</Field>
              <div className="col-span-2">
                <Field label="Dietary Needs">{renderArray(log.dietary)}</Field>
              </div>
            </div>
            <ItemSources kind="logistics" rows={log.sources} />
          </section>
        </div>
      </div>

      {budget && (
        <section style={order(4)} className="mt-10 border-t border-gw-stone/70 pt-8">
          <div className="mb-2 flex flex-col justify-between gap-2 md:flex-row md:items-center">
            <SectionTitle icon={<Wallet className="h-5 w-5" aria-hidden />}>Budget Estimate</SectionTitle>
            <p className={`text-body-s font-semibold ${budget.complete ? 'text-gw-pass-fg' : 'text-gw-incomplete-fg'}`}>
              {budget.statusLabel} · {budget.comparison}
            </p>
          </div>
          <ul className="divide-y divide-gw-stone/70 border-y border-gw-stone/70">
            {budget.lines.map((line) => (
              <li key={line.label} className="py-3">
                <div className="flex justify-between gap-4">
                  <span className="font-semibold text-gw-ink">{line.label}</span>
                  <span className="tabular font-semibold text-gw-ink">{line.amount}</span>
                </div>
                <p className="mt-1 text-body-s text-gw-ink-soft">
                  {line.source}{line.counted ? '' : ' · not in the total'}
                </p>
                {line.note && <p className="mt-1 text-body-s text-gw-ink-soft">{line.note}</p>}
              </li>
            ))}
          </ul>
          {budget.missing.length > 0 && (
            <p className="mt-4 text-body-s font-semibold text-gw-incomplete-fg">
              Not included yet: {budget.missing.join(', ')}.
            </p>
          )}
          {budget.notes.length > 0 && (
            <ul className="ml-5 mt-3 list-disc space-y-1 text-body-s text-gw-ink-soft">
              {budget.notes.map((note) => <li key={note}>{note}</li>)}
            </ul>
          )}
        </section>
      )}

      {/* "📋 Recommended Next Steps" follows the logistics and budget sections directly, and its
          list is the first keyed list after them (tests read the plan in this order). */}
      <section style={order(5)} className="mt-10 border-t border-gw-stone/70 pt-8">
        <h3 className="font-display text-[26px] font-semibold leading-tight text-gw-ink"><span aria-hidden="true">📋</span> Recommended Next Steps</h3>
        <ol className="mt-4 space-y-2 text-body-s text-gw-ink">
          {view.nextSteps.map((step, i) => (
            <li key={step} className="flex gap-3">
              <span className="tabular w-5 shrink-0 font-semibold text-gw-rain">{i + 1}.</span> {step}
            </li>
          ))}
        </ol>
      </section>

      <section style={order(6)} className="mt-8 rounded-surface bg-gw-canvas/70 p-5 sm:p-6">
        <SectionTitle icon={<ListChecks className="h-5 w-5" aria-hidden />}>Still to check</SectionTitle>
        <ul className="mt-4 space-y-2 text-body-s text-gw-ink">
          {followUps.map((item) => <li key={item} className="border-l-2 border-gw-sand pl-3">{item}</li>)}
        </ul>
      </section>

      {view.disclaimer && (
        <p className="mt-6 text-body-s text-gw-ink-soft">{view.disclaimer}</p>
      )}

      <div style={order(7)} className="mt-10 flex flex-col gap-3 border-t border-gw-stone/70 pt-6 sm:flex-row sm:justify-end" data-print-hide>
        <Button variant="secondary" onClick={() => window.print()}>
          <Printer className="h-4 w-4" aria-hidden /> Print this plan
        </Button>
        {onAddToFavorites && (
          <Button variant="secondary" onClick={onAddToFavorites}>Save Plan</Button>
        )}
        <Button onClick={onReset}>New Plan</Button>
      </div>
    </article>
  );
};

export default FinalizedPlanDisplay;
