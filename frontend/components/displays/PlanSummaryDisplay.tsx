// frontend/components/displays/PlanSummaryDisplay.tsx
// Decision Cards for a paused step (doc 06 §5, doc 08 §3).
//
// Contracts (E04):
// - Hook-free: tests call this component as a plain function (TC-28).
// - The option list is the first keyed array in the returned tree, and every card's
//   "Select This Option" button is a literal element in it with its onClick (TC-28).
// - Card title is an <h3>; the title and its button share the <li> ancestor (TC-08).
// - Provenance ("Synthetic demo data") is visible outside the collapsed sources (TC-09).
// - Pinned texts: BUDGET NEEDS ATTENTION, CRITICAL TRAVEL DETAILS REQUIRED,
//   LOGISTICS PREFERENCES REQUIRED, "Skip & force retry anyway", "🔄 Regenerate" (TC-26/27).
// - Payloads unchanged: {type:'select', selected_id, display_name} / {type:'redo', target_node}.
import React from 'react';
import { Stethoscope, Plane, MapPinned, CircleAlert, OctagonX, MapPin } from 'lucide-react';
import Button from '../ui/Button';
import ProvenanceChip, { type ProvenanceKind } from '../ui/ProvenanceChip';
import { InterruptData } from '../../types/agent';
import { toOptionCard, SOURCE_LABELS, AMOUNT_LABELS, type OptionCardView } from '../../lib/planView';

interface PlanSummaryProps {
  content: {
    planning_type: InterruptData['planning_type'];
    payload: InterruptData;
  };
  onSelect: (decision: any) => void;
}

const GROUP: Record<string, { title: string; intro: string; Icon: typeof Stethoscope }> = {
  medical_plans: {
    title: 'Choose a treatment option',
    intro: "Compare the options and choose one. Choosing doesn't book anything.",
    Icon: Stethoscope,
  },
  travel_arrangements: {
    title: 'Choose travel options',
    intro: "Sample ways to get there and places to stay. Choosing one doesn't book anything.",
    Icon: Plane,
  },
  travel_logistics: {
    title: 'Choose local logistics',
    intro: 'Suggestions for getting around and eating near the hospital, based on your needs.',
    Icon: MapPinned,
  },
};

const redoTargetMap: Record<string, string> = {
  medical_plans: 'medical_dept',
  travel_arrangements: 'travel_dept',
  travel_logistics: 'logistics_dept'
};

// The provenance of a card's name and of its price, from the card's own source rows.
const nameKind = (value: string): ProvenanceKind =>
  value === SOURCE_LABELS.synthetic ? 'synthetic'
    : value.startsWith(SOURCE_LABELS.kb) ? 'kb'
      : value === SOURCE_LABELS.ai ? 'ai' : 'unknown';
const shortLabel = (value: string) => {
  if (value.startsWith(SOURCE_LABELS.kb)) return 'Name listed in the knowledge base (seed data)';
  return value.split(' · ')[0];
};

// Where the card's name comes from (a chip) and what its price is (a caption under the price).
function provenanceOf(card: OptionCardView) {
  const rows = card.sources ?? [];
  const nameRow = rows.find((r) => r.label === 'Source' || r.label === 'Facility name');
  const priceRow = rows.find((r) => r.label === 'Price' || r.label === 'Estimated cost');
  return {
    chips: nameRow ? [{ kind: nameKind(nameRow.value), text: shortLabel(nameRow.value) }] : [],
    priceLabel: priceRow?.value ?? null,
  };
}

// A plain anchor, not next/link: this component must load under the plain-Node test
// loader (test/support/ts-hooks.mjs), which cannot resolve the next/link entry point.
const ProfileLink: React.FC = () => (
  // eslint-disable-next-line @next/next/no-html-link-for-pages
  <a href="/profile" className="inline-flex min-h-[44px] items-center text-body-s font-semibold text-gw-rain underline underline-offset-4">
    Open your Profile page
  </a>
);

const PlanSummaryDisplay: React.FC<PlanSummaryProps> = ({ content, onSelect }) => {
  const { planning_type, payload } = content;
  const group = GROUP[planning_type] || { title: 'Choose an option', intro: 'Compare the options below.', Icon: MapPinned };
  const targetNode = redoTargetMap[planning_type];
  const cards = (payload?.output || []).map(toOptionCard);
  const isOutputEmpty = cards.length === 0;
  const isTravel = planning_type === 'travel_arrangements';
  // S6-B1 F2: the deterministic medical recovery check stopped the plan. Regenerating
  // or retrying cannot change that; payload.message says what does.
  const recoveryStop = payload?.recovery_stop ?? null;

  const recoveryPanel = recoveryStop ? (
    <div role="status"
         className={`flex gap-3 rounded-surface border-l-4 px-5 py-4 ${recoveryStop === 'block'
           ? 'border-gw-block-fg/70 bg-gw-block-bg text-gw-block-fg' : 'border-gw-incomplete-fg/60 bg-gw-incomplete-bg text-gw-incomplete-fg'}`}>
      {recoveryStop === 'block' ? <OctagonX className="mt-0.5 h-5 w-5 shrink-0" aria-hidden /> : <CircleAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />}
      <div className="space-y-2">
        <h3 className="text-h3 font-semibold">
          {recoveryStop === 'block' ? "Your trip dates don't fit the recovery period" : "We couldn't complete the recovery check"}
        </h3>
        <p className="text-body-s text-gw-ink">{payload?.message ?? 'Check the dates on your Profile page, then start a new plan.'}</p>
        <ProfileLink />
      </div>
    </div>
  ) : null;

  if (isOutputEmpty) {
    if (recoveryPanel) return <div className="w-full">{recoveryPanel}</div>;

    // W2-3: the medical step pauses with no options only when the profile budget
    // can't be used; payload.message says why. Redoing the step reuses the same
    // profile, so no retry link is offered: the fix is on the Profile page.
    const isBudgetStop = planning_type === 'medical_plans';
    const emptyTitle = isBudgetStop ? 'BUDGET NEEDS ATTENTION'
      : isTravel ? 'CRITICAL TRAVEL DETAILS REQUIRED' : 'LOGISTICS PREFERENCES REQUIRED';
    const emptyDesc = isBudgetStop
      ? payload?.message ?? "We couldn't use the budget on your profile. Check it on your Profile page, then start a new plan."
      : isTravel
      ? payload?.message ?? 'We need your departure city and travel dates to suggest travel. Add them in the message box, for example "Flying from Kota Kinabalu, 10 June to 15 June".'
      : 'To suggest transport and dining, tell us about any dietary or accessibility needs in the message box, for example "Wheelchair access, halal food".';

    return (
      <div className="w-full rounded-surface border-l-4 border-gw-incomplete-fg/60 bg-gw-incomplete-bg px-5 py-5 motion-safe:animate-gw-rise">
        <div className="flex gap-3">
          <CircleAlert className="mt-0.5 h-5 w-5 shrink-0 text-gw-incomplete-fg" aria-hidden />
          <div className="min-w-0 space-y-2">
            {/* Pinned wording (E04 TC-26); shown at heading size with normal tracking. */}
            <h3 className="text-h3 font-semibold text-gw-incomplete-fg">{emptyTitle}</h3>
            <p className="text-body-s text-gw-ink">{emptyDesc}</p>
            {isBudgetStop && (
              <ProfileLink />
            )}
            {!isBudgetStop && (
              <p className="pt-1 text-body-s text-gw-ink-soft">
                <button
                  type="button"
                  onClick={() => onSelect({ type: 'redo', target_node: targetNode })}
                  className="min-h-[44px] font-semibold text-gw-rain underline underline-offset-4"
                >
                  Skip & force retry anyway
                </button>
                {' '}if you would rather continue without adding details.
              </p>
            )}
          </div>
        </div>
      </div>
    );
  }

  const { Icon } = group;

  return (
    <section aria-label={group.title} className="w-full space-y-5">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <p className="mb-1 flex items-center gap-2 text-body-s font-semibold text-gw-rain">
            <Icon className="h-4 w-4" aria-hidden /> Your choice is needed
          </p>
          <h2 className="font-display text-display-m font-semibold text-gw-ink">{group.title}</h2>
          <p className="mt-1 max-w-[62ch] text-body-s text-gw-ink-soft">{group.intro}</p>
        </div>
        {!recoveryStop && (
          <div className="shrink-0 sm:text-right">
            <Button variant="secondary" size="sm" onClick={() => onSelect({ type: 'redo', target_node: targetNode })}>
              <span aria-hidden="true">🔄</span> Regenerate
            </Button>
            <p className="mt-1 max-w-[28ch] text-caption text-gw-ink-soft">Asks for a different set of options for this step.</p>
          </div>
        )}
      </div>

      {recoveryPanel}

      {payload?.message && !recoveryStop && (
        <div role="status" className="flex gap-3 rounded-surface border-l-4 border-gw-incomplete-fg/60 bg-gw-incomplete-bg/80 px-4 py-3">
          <CircleAlert className="mt-0.5 h-5 w-5 shrink-0 text-gw-incomplete-fg" aria-hidden />
          <div>
            <p className="text-body-s font-semibold text-gw-incomplete-fg">Review before continuing</p>
            <p className="text-body-s text-gw-ink">{payload.message}</p>
          </div>
        </div>
      )}

      {isTravel && (
        <p className="text-body-s text-gw-ink-soft">
          These are sample travel options, not live flight or hotel availability.
        </p>
      )}

      <ul className="gw-stagger divide-y divide-gw-stone/70 overflow-hidden rounded-surface border border-gw-stone/80 bg-gw-rice shadow-elev-1">
        {cards.map((card, i) => (
          <li key={card.id}
              style={{ '--i': i } as React.CSSProperties}
              className="group relative grid grid-cols-1 gap-x-8 gap-y-4 px-5 py-5 transition-colors duration-quick ease-standard
                         before:absolute before:inset-y-4 before:left-0 before:w-[3px] before:origin-center before:scale-y-0 before:rounded-full before:bg-gw-rain
                         before:transition-transform before:duration-base before:ease-enter
                         hover:bg-white/70 hover:before:scale-y-100 focus-within:bg-white/70 focus-within:before:scale-y-100
                         sm:px-7 md:grid-cols-[minmax(0,1fr)_13rem]">
            <div className="min-w-0">
              <h3 className="text-h3 font-semibold text-gw-ink">{card.title}</h3>
              <ul className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5" aria-label="Where this comes from">
                {provenanceOf(card).chips.map((chip) => (
                  <li key={`${chip.kind}-${chip.text}`}><ProvenanceChip kind={chip.kind}>{chip.text}</ProvenanceChip></li>
                ))}
                {card.location && (
                  <li className="flex items-center gap-1.5 text-body-s text-gw-ink-soft">
                    <MapPin className="h-4 w-4 shrink-0" aria-hidden />{card.location}
                  </li>
                )}
              </ul>
              <p className="mt-3 max-w-[64ch] text-body-s text-gw-ink">
                {card.description || "No description is available for this option."}
              </p>
              {card.sources && card.sources.length > 0 && (
                <details className="gw-disclosure group/src mt-2">
                  <summary className="inline-flex min-h-[36px] cursor-pointer items-center gap-1.5 text-body-s font-semibold text-gw-rain">
                    <span aria-hidden="true" className="inline-block transition-transform duration-quick group-open/src:rotate-90">›</span> Sources
                  </summary>
                  <dl className="mt-1 space-y-1 border-l-2 border-gw-stone pl-3 text-body-s text-gw-ink-soft" data-sources={card.sourceKind ?? 'medical'}>
                    {card.sources.map((s) => (
                      <div key={s.label}><dt className="inline font-semibold text-gw-ink">{s.label}:</dt> <dd className="inline">{s.value}</dd></div>
                    ))}
                  </dl>
                </details>
              )}
            </div>
            <div className="flex flex-col gap-3 md:items-end md:text-right">
              <p>
                <span className="tabular block font-display text-[24px] font-semibold leading-tight text-gw-ink md:whitespace-nowrap">{card.price}</span>
                {provenanceOf(card).priceLabel && <span className="block text-caption text-gw-ink-soft">{provenanceOf(card).priceLabel}</span>}
              </p>
              <Button
                fullWidth
                className="md:mt-auto"
                onClick={() => onSelect({ type: 'select', selected_id: card.id, display_name: card.title })}
              >
                Select This Option
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
};

export default PlanSummaryDisplay;
