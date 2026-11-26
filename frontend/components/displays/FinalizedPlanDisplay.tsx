// frontend/components/displays/FinalizedPlanDisplay.tsx
import React from 'react';
import LiquidGlassButton from '../ui/LiquidGlassButton';
import {
  toPlanView, MEDICAL_CONFIRM_NOTE, PLANNING_DISCLAIMER, PLAN_NOT_SAVED_NOTE, PRODUCT_NAME, type RecoveryStatus,
} from '../../lib/planView';

// Logistics in a plan are suggestions: nothing is booked or confirmed by GoWell MY.
const NOT_BOOKED = 'Included in plan · not booked';
const NOT_INCLUDED = 'Not included';

// E-3: one look per recovery outcome, so PASS, BLOCK and INCOMPLETE are never confused.
const RECOVERY_STYLES: Record<RecoveryStatus, { box: string; badge: string; icon: string }> = {
  pass: { box: 'border-emerald-500/30', badge: 'bg-emerald-500/15 text-emerald-300', icon: '✓' },
  block: { box: 'border-rose-500/40', badge: 'bg-rose-500/15 text-rose-300', icon: '✕' },
  incomplete: { box: 'border-amber-500/40', badge: 'bg-amber-500/15 text-amber-300', icon: '!' },
  not_checked: { box: 'border-white/10', badge: 'bg-white/5 text-gray-400', icon: '?' },
};

// E-5B B1: where a flight, hotel or logistics detail comes from (synthetic demo data).
const ItemSources: React.FC<{ kind: string; rows: { label: string; value: string }[] }> = ({ kind, rows }) =>
  rows.length === 0 ? null : (
    <dl data-sources={kind} className="mt-3 space-y-0.5 text-[11px] text-gray-400">
      {rows.map((s) => (
        <div key={s.label}><dt className="inline font-semibold">{s.label}:</dt> <dd className="inline">{s.value}</dd></div>
      ))}
    </dl>
  );

interface FinalizedPlanProps {
  // A FinalProposal from the backend, or a plan saved in the older format.
  plan: unknown;
  onReset: () => void;
  onAddToFavorites?: () => void;
  onEditPlan?: () => void;
}

const FinalizedPlanDisplay: React.FC<FinalizedPlanProps> = ({ plan, onReset, onAddToFavorites, onEditPlan }) => {
  const view = toPlanView(plan);
  if (!view) return null;

  const renderArray = (arr?: string[]) => (!arr || arr.length === 0 ? 'Not specified' : arr.join(', '));
  const { medical: med, flight, hotel: acc, logistics: log, budget, recovery } = view;

  return (
    <div className="max-w-5xl mx-auto p-4 md:p-8 animate-in fade-in zoom-in-95 duration-700">
      
      <div className="flex flex-col md:flex-row justify-between items-center bg-gray-900/80 backdrop-blur-2xl p-8 rounded-3xl border border-white/10 shadow-2xl mb-6 relative overflow-hidden">
        <div className="absolute top-0 right-0 w-64 h-64 bg-emerald-500/10 rounded-full blur-[80px] -mr-20 -mt-20"></div>
        <div className="z-10 text-center md:text-left mb-6 md:mb-0">
          <h2 className="text-3xl md:text-4xl font-black text-transparent bg-clip-text bg-gradient-to-r from-emerald-400 to-teal-200 mb-2 tracking-tight">
            {view.title || `Your ${PRODUCT_NAME} Plan`}
          </h2>
          <p className="text-emerald-500/80 text-sm uppercase tracking-widest font-bold flex items-center justify-center md:justify-start gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
            Status: {view.statusLabel}
          </p>
        </div>
        <div className="z-10 bg-black/40 px-8 py-5 rounded-2xl border border-white/5 shadow-inner text-center backdrop-blur-md">
          {budget ? (
            <>
              <h3 className="text-xs uppercase tracking-widest text-gray-500 mb-1">{budget.headlineLabel}</h3>
              <p className="text-4xl font-mono font-black text-white">{budget.headline}</p>
              <p data-budget-status={budget.complete ? 'complete' : 'not-complete'}
                 className={`text-xs mt-2 font-semibold ${budget.complete ? 'text-emerald-400' : 'text-amber-300'}`}>
                {budget.statusLabel}
              </p>
            </>
          ) : (
            <>
              <h3 className="text-xs uppercase tracking-widest text-gray-500 mb-1">Total Estimated Budget</h3>
              <p className="text-4xl font-mono font-black text-white">{view.total}</p>
            </>
          )}
        </div>
      </div>

      {/* WS-D: always shown. Planning information only; the plan is kept in this tab only. */}
      <div data-plan-disclaimer className="mb-6 bg-gray-900/60 border border-white/10 rounded-2xl px-5 py-3 text-xs text-gray-300 space-y-1">
        <p>{PLANNING_DISCLAIMER}</p>
        <p data-plan-not-saved>{PLAN_NOT_SAVED_NOTE}</p>
      </div>

      {view.demoNotice && (
        <div data-demo-notice className="mb-6 bg-amber-950/40 border border-amber-400/50 rounded-2xl px-5 py-4 text-sm text-amber-200 font-semibold">
          {view.demoNotice}
        </div>
      )}

      {/* E-3: always shown, "Recovery not checked" when the plan has no check. */}
      {(
        <div data-recovery-status={recovery.status}
             className={`mb-6 bg-gray-900/60 backdrop-blur-xl p-6 rounded-3xl border shadow-lg ${RECOVERY_STYLES[recovery.status].box}`}>
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-2 mb-4 border-b border-white/5 pb-4">
            <h3 className="text-lg font-bold text-gray-100">Trip-date recovery check</h3>
            <span className={`text-sm font-semibold px-3 py-1 rounded-full ${RECOVERY_STYLES[recovery.status].badge}`}>
              {RECOVERY_STYLES[recovery.status].icon} {recovery.statusLabel}
            </span>
          </div>
          {recovery.notPassedNote && (
            <p data-recovery-not-passed className="text-sm font-semibold text-amber-300 mb-2">{recovery.notPassedNote}</p>
          )}
          {recovery.summary && <p className="text-sm text-gray-300 mb-4">{recovery.summary}</p>}
          {recovery.rows.length > 0 && (
            <dl className="grid grid-cols-2 md:grid-cols-3 gap-3 text-sm mb-4">
              {recovery.rows.map((row) => (
                <div key={row.label} className="bg-black/20 p-3 rounded-xl border border-white/5">
                  <dt className="text-[10px] text-gray-500 uppercase tracking-wider">{row.label}</dt>
                  <dd className="text-gray-100 font-mono mt-1">{row.value}</dd>
                </div>
              ))}
            </dl>
          )}
          {recovery.missing.length > 0 && (
            <div className="mb-4">
              <p className="text-sm font-semibold text-amber-300">Missing information:</p>
              <ul className="list-disc list-inside text-sm text-amber-200/90">
                {recovery.missing.map((gap) => <li key={gap}>{gap}</li>)}
              </ul>
            </div>
          )}
          {recovery.basis && <p className="text-[11px] text-gray-400 mb-1">{recovery.basis}</p>}
          <p className="text-[11px] text-gray-500 italic">{recovery.disclaimer}</p>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-12 gap-6">
        
        <div className="md:col-span-7 bg-gray-900/60 backdrop-blur-xl p-6 md:p-8 rounded-3xl border border-blue-500/20 shadow-lg relative group hover:border-blue-500/40 transition-all">
          <div className="absolute top-0 right-0 w-32 h-32 bg-blue-500/10 rounded-full blur-[50px] transition-all group-hover:bg-blue-500/20"></div>
          <div className="flex items-center gap-3 mb-6 border-b border-white/5 pb-4">
            <div className="p-2.5 bg-blue-500/20 rounded-xl text-blue-400">🏥</div>
            <h3 className="text-xl font-bold text-gray-100">Medical Procedure</h3>
          </div>
          <div className="space-y-5">
            <div>
              <p className="text-xs text-gray-500 uppercase tracking-wider mb-1">Facility</p>
              <p className="text-lg font-semibold text-white">{med?.facility || 'N/A'}</p>
            </div>
            <div>
              <p className="text-xs text-gray-500 uppercase tracking-wider mb-1">Treatment</p>
              <p className="text-base text-gray-200">{med?.treatment || 'N/A'}</p>
            </div>
            <div className="grid grid-cols-2 gap-4 bg-black/20 p-4 rounded-2xl border border-white/5">
              <div>
                <p className="text-[10px] text-gray-500 uppercase tracking-wider">Estimated Cost</p>
                <p className="text-sm font-mono text-blue-300 mt-1">{med?.cost || 'N/A'}</p>
              </div>
              <div>
                <p className="text-[10px] text-gray-500 uppercase tracking-wider">Recovery</p>
                <p className="text-sm text-emerald-400 mt-1">{med?.recovery || 'N/A'}</p>
              </div>
            </div>
            {med && med.sources.length > 0 && (
              <div data-sources="medical">
                <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">Sources</p>
                <dl className="space-y-0.5 text-[11px] text-gray-400">
                  {med.sources.map((s) => (
                    <div key={s.label}><dt className="inline font-semibold">{s.label}:</dt> <dd className="inline">{s.value}</dd></div>
                  ))}
                </dl>
                <p className="text-[11px] text-gray-500 italic mt-2">{MEDICAL_CONFIRM_NOTE}</p>
              </div>
            )}
          </div>
        </div>

        <div className="md:col-span-5 bg-gray-900/60 backdrop-blur-xl p-6 rounded-3xl border border-amber-500/20 shadow-lg flex flex-col group hover:border-amber-500/40 transition-all">
          <div className="flex items-center gap-3 mb-4 border-b border-white/5 pb-4 shrink-0">
            <div className="p-2 bg-amber-500/20 rounded-xl text-amber-400">🏨</div>
            <h3 className="text-lg font-bold text-gray-100">Accommodation</h3>
          </div>
          {acc ? (
            <div className="space-y-3 flex-1">
              <p className="font-bold text-white text-base">{acc.name}</p>
              <p className="text-xs text-gray-400">{acc.location}</p>
              <p className="text-xs px-2 py-1 bg-amber-500/10 text-amber-300 inline-block rounded border border-amber-500/20">{acc.type || 'Room type to confirm'}</p>
              <div className="flex justify-between items-center mt-auto pt-4 border-t border-white/5">
                <div className="text-left">
                  <p className="text-[10px] text-gray-500 uppercase">Check-in</p>
                  <p className="text-xs text-white font-mono mt-0.5">{acc.checkIn}</p>
                </div>
                <div className="text-right">
                  <p className="text-[10px] text-gray-500 uppercase">Check-out</p>
                  <p className="text-xs text-white font-mono mt-0.5">{acc.checkOut}</p>
                </div>
              </div>
              <ItemSources kind="hotel" rows={acc.sources} />
            </div>
          ) : (
            <div className="flex-1 flex flex-col items-center justify-center text-center opacity-40">
              <p className="text-sm text-gray-400">No hotel selected.</p>
            </div>
          )}
        </div>

        <div className="md:col-span-6 bg-gray-900/60 backdrop-blur-xl p-6 rounded-3xl border border-purple-500/20 shadow-lg flex flex-col group hover:border-purple-500/40 transition-all">
          <div className="flex items-center gap-3 mb-5 border-b border-white/5 pb-4 shrink-0">
            <div className="p-2 bg-purple-500/20 rounded-xl text-purple-400">✈️</div>
            <h3 className="text-lg font-bold text-gray-100">Flight Details</h3>
          </div>
          {flight ? (
            <div className="flex-1 flex flex-col justify-center space-y-4">
              <div className="flex justify-between items-center">
                <p className="font-bold text-white text-lg">{flight.airline}</p>
                <p className="text-xs text-gray-400 font-mono bg-black/30 px-3 py-1.5 rounded-lg border border-white/5">{flight.reference}</p>
              </div>
              <div className="flex items-center justify-between bg-black/20 p-4 rounded-2xl border border-white/5 relative">
                <div className="text-center z-10 bg-black/40 px-4 py-3 rounded-xl backdrop-blur-md shadow-lg">
                  <p className="text-2xl font-black font-mono text-white">{flight.from}</p>
                  <p className="text-xs text-gray-400 mt-1">{flight.departure}</p>
                </div>
                <div className="flex-1 border-t-2 border-dashed border-purple-500/30 mx-4 relative">
                  <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 text-purple-400 bg-gray-900 px-2 rounded-full">✈</div>
                </div>
                <div className="text-center z-10 bg-black/40 px-4 py-3 rounded-xl backdrop-blur-md shadow-lg">
                  <p className="text-2xl font-black font-mono text-white">{flight.to}</p>
                  <p className="text-xs text-gray-400 mt-1">{flight.arrival}</p>
                </div>
              </div>
              <ItemSources kind="flight" rows={flight.sources} />
            </div>
          ) : (
            <div className="flex-1 flex flex-col items-center justify-center border-2 border-dashed border-white/5 rounded-2xl p-6 opacity-50">
              <span className="text-3xl mb-2 grayscale">🛬</span>
              <p className="text-sm text-gray-400">No flight selected.</p>
            </div>
          )}
        </div>

        <div className="md:col-span-6 bg-gray-900/60 backdrop-blur-xl p-6 rounded-3xl border border-emerald-500/20 shadow-lg group hover:border-emerald-500/40 transition-all">
          <div className="flex items-center gap-3 mb-5 border-b border-white/5 pb-4">
            <div className="p-2 bg-emerald-500/20 rounded-xl text-emerald-400">🚕</div>
            <h3 className="text-lg font-bold text-gray-100">Local Logistics</h3>
          </div>
          <p className="mb-4 text-[11px] text-gray-500">{PRODUCT_NAME} suggests options only; it does not book or confirm these services.</p>
          <div className="grid grid-cols-2 gap-y-4 gap-x-2 text-sm">
            <div>
              <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">Airport Pickup</p>
              {/* A suggestion in the plan is not a booking (Stage 0 DB-2, C1 P1-1). */}
              <p className="text-gray-200">{log.pickup ? NOT_BOOKED : NOT_INCLUDED}</p>
            </div>
            <div>
              <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">SIM Card</p>
              <p className="text-gray-200">{log.simCard ? NOT_BOOKED : NOT_INCLUDED}</p>
            </div>
            <div className="col-span-2">
              <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">Dietary Needs</p>
              <p className="text-gray-300 bg-black/20 p-2 rounded-lg border border-white/5">{renderArray(log.dietary)}</p>
            </div>
          </div>
          <ItemSources kind="logistics" rows={log.sources} />
        </div>

      </div>

      {budget && (
        <div className="mt-6 bg-gray-900/60 backdrop-blur-xl p-6 rounded-3xl border border-amber-500/20 shadow-lg">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-2 mb-4 border-b border-white/5 pb-4">
            <h3 className="text-lg font-bold text-gray-100">💰 Budget Estimate</h3>
            <p className={`text-sm font-semibold ${budget.complete ? 'text-emerald-400' : 'text-amber-300'}`}>
              {budget.statusLabel} · {budget.comparison}
            </p>
          </div>
          <ul className="space-y-3 text-sm">
            {budget.lines.map((line) => (
              <li key={line.label} className="bg-black/20 p-3 rounded-xl border border-white/5">
                <div className="flex justify-between gap-4">
                  <span className="text-gray-200 font-semibold">{line.label}</span>
                  <span className="font-mono text-white">{line.amount}</span>
                </div>
                <p className="text-[11px] text-gray-400 mt-1">
                  {line.source}{line.counted ? '' : ' · not in the total'}
                </p>
                {line.note && <p className="text-[11px] text-gray-500 mt-1">{line.note}</p>}
              </li>
            ))}
          </ul>
          {budget.missing.length > 0 && (
            <p className="mt-4 text-sm text-amber-300">
              Not included yet: {budget.missing.join(', ')}.
            </p>
          )}
          {budget.notes.length > 0 && (
            <ul className="mt-3 list-disc list-inside text-[11px] text-gray-400 space-y-1">
              {budget.notes.map((note) => <li key={note}>{note}</li>)}
            </ul>
          )}
        </div>
      )}

      <div className="mt-6 flex flex-col md:flex-row gap-6">
        <div className="flex-1 bg-gradient-to-br from-gray-900/80 to-black/60 backdrop-blur-xl p-6 rounded-3xl border border-white/10 shadow-lg">
          <h4 className="text-emerald-400 font-bold mb-4 flex items-center gap-2">
            <span>📋</span> Recommended Next Steps
          </h4>
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm text-gray-300">
            {view.nextSteps.map((step, i) => (
              <li key={step} className="flex items-start gap-2 bg-white/5 p-3 rounded-xl border border-white/5">
                <span className="text-emerald-500 font-bold">{i + 1}.</span> {step}
              </li>
            ))}
          </ul>
        </div>
        
        <div className="md:w-1/3 flex flex-col justify-between gap-4">
          <div className="bg-red-950/20 p-4 rounded-3xl border border-red-500/20 text-center flex-1 flex items-center justify-center">
            <p className="text-[11px] text-red-300/80 leading-relaxed italic px-2">
              {view.disclaimer}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <LiquidGlassButton onClick={onReset} className="w-full text-xs py-3 bg-gray-700/50 hover:bg-gray-600/50">
              New Plan
            </LiquidGlassButton>
            {onAddToFavorites && (
              <LiquidGlassButton onClick={onAddToFavorites} className="w-full text-xs py-3 bg-emerald-600/80 hover:bg-emerald-500/80 text-white border-emerald-400/30">
                Save Plan
              </LiquidGlassButton>
            )}
          </div>
        </div>
      </div>

    </div>
  );
};

export default FinalizedPlanDisplay;