// frontend/components/displays/HistoricalPlanCard.tsx
// One plan-session row. Finished plans are never written to the session document (kept
// in the tab only), so a row without one says so instead of implying a stored plan.
import React from 'react';
import { Trash2 } from 'lucide-react';
import { SavedSession } from '../../types/agent';
import { toPlanView } from '../../lib/planView';

interface HistoricalPlanProps {
  plan: SavedSession;
  onLoad: (plan: SavedSession) => void;
  onDelete?: (planId: string) => void;
}

const HistoricalPlanCard: React.FC<HistoricalPlanProps> = ({ plan, onLoad, onDelete }) => {
  // The plan itself sits under final_report on the saved session document.
  const view = toPlanView(plan.final_report);
  const treatment = view?.medical?.treatment;
  const facility = view?.medical?.facility;
  const title = [treatment, facility].filter(Boolean).join(' at ') || 'Planning session';
  const status = view?.statusLabel || 'Finished plan not saved';
  const timestamp = plan.timestamp?.toDate
    ? plan.timestamp.toDate().toLocaleString('en-MY', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
    : 'Date not recorded';
  const shortId = plan.id?.substring(0, 8).toUpperCase() || 'NEW';
  const titleId = `session-${shortId}`;

  return (
    <div className="flex flex-col gap-4 px-5 py-4 transition-colors duration-quick ease-standard hover:bg-white/70 focus-within:bg-white/70 sm:flex-row sm:items-center sm:justify-between sm:px-6">
      <div className="min-w-0">
        <h3 id={titleId} className="text-h3 font-semibold text-gw-ink">{title}</h3>
        <p className="mt-1 text-body-s text-gw-ink-soft">
          <span className="font-semibold text-gw-ink">Status:</span> {status}
          <span className="mx-2 text-gw-stone" aria-hidden="true">|</span>
          <span className="tabular">{timestamp}</span>
        </p>
        <p className="mt-0.5 text-caption text-gw-muted">Session {shortId}</p>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        <button
          type="button"
          onClick={() => onLoad(plan)}
          aria-describedby={titleId}
          className="inline-flex min-h-[44px] items-center justify-center rounded-control bg-gw-rain px-5 font-semibold text-white transition-colors duration-quick hover:bg-gw-rain-deep"
        >
          Open session
        </button>
        {onDelete && plan.id && (
          <button
            type="button"
            onClick={() => onDelete(plan.id)}
            aria-label={`Delete session ${shortId}`}
            className="inline-flex h-11 w-11 items-center justify-center rounded-control border border-gw-control text-gw-ink-soft transition-colors duration-quick hover:border-gw-block-fg hover:text-gw-block-fg"
          >
            <Trash2 className="h-5 w-5" aria-hidden />
          </button>
        )}
      </div>
    </div>
  );
};

export default HistoricalPlanCard;
