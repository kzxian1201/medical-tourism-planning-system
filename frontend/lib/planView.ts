// frontend/lib/planView.ts
//
// Turns backend payloads into what the components render. Components should
// not reach into FinalProposal (or the older saved-plan shape) directly; when
// the backend contract changes, this is the only file that needs to follow.
import type {
  AccommodationOption,
  FinalProposal,
  FlightOptionSummary,
  MedicalPlanOption,
  Money,
  MoneyRange,
} from '../types/generated/contract';

type Loose = Record<string, any>;

const isObject = (v: unknown): v is Loose => typeof v === 'object' && v !== null;

const fmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 0 });

const isFiniteNumber = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const isNonBlankText = (v: unknown): v is string => typeof v === 'string' && v.trim() !== '';

// Display text for a value that should be a label. Payload fields can hold any JSON
// value (logistics suggestions are free-form), and React cannot render an object.
const text = (v: unknown): string => (typeof v === 'string' ? v : isFiniteNumber(v) ? String(v) : '');

export const FALLBACK_MONEY = 'N/A';

// Strict on purpose: anything that is not a usable amount shows "N/A" rather than a
// made-up price (a text amount, NaN, a reversed range, a boolean ...).
export function formatMoney(value: Money | MoneyRange | number | string | null | undefined | unknown): string {
  if (typeof value === 'string') return value.trim() ? value : FALLBACK_MONEY;
  if (typeof value === 'number') return Number.isFinite(value) ? `USD ${fmt(value)}` : FALLBACK_MONEY;
  if (!isObject(value) || Array.isArray(value)) return FALLBACK_MONEY;
  const cur = isNonBlankText(value.currency) ? value.currency : 'USD';
  if ('amount' in value) return isFiniteNumber(value.amount) ? `${cur} ${fmt(value.amount)}` : FALLBACK_MONEY;
  if ('min' in value && 'max' in value) {
    const { min, max } = value;
    if (!isFiniteNumber(min) || !isFiniteNumber(max) || min > max) return FALLBACK_MONEY;
    return min === max ? `${cur} ${fmt(min)}` : `${cur} ${fmt(min)} – ${fmt(max)}`;
  }
  return FALLBACK_MONEY;
}

// ---------------------------------------------------------------------------
// Option cards (interrupts)
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Medical catalogue provenance (E-4)
// ---------------------------------------------------------------------------
// Where each medical detail comes from. The only system evidence is catalogue_match
// (the backend's deterministic match against the GoWell MY knowledge base, 2024 seed
// data). The plan's own `provenance` is model output and never raises a label;
// only is_mock_data lowers everything to "Synthetic demo data". Nothing is ever
// labelled verified: GoWell MY has no verification process for medical data.

export interface SourceRow {
  label: string;
  value: string;
}

// A knowledge-base match is a name match only: it says the name is listed in the
// seed catalogue, not that the description, address, price or any other detail
// came from that record. The record date is when the seed record was last edited,
// never a date on which anything was checked.
export const SOURCE_LABELS = {
  kb: 'Name listed in the GoWell MY knowledge base · seed data, not a live record; other details are not from this record',
  ai: 'Name reported by the planning assistant · not verified',
  estimate: 'Indicative estimate from the planning assistant · not a quote',
  recovery: 'Reported by the planning assistant · not clinically verified',
  unknown: 'Unknown',
  synthetic: 'Synthetic demo data',
  legacy: 'Not recorded (plan saved in an older format)',
} as const;

// E-5B B1: amounts are labelled by what they are. Synthetic, unknown and
// assistant-reported amounts never share a label, and an unknown amount is never
// called synthetic (or the reverse).
export const AMOUNT_LABELS = {
  synthetic: 'Synthetic demo data · not a real price',
  unknown: 'Unknown · not provided',
  ai: 'Reported by the planning assistant · not verified',
} as const;

// E-5B B1: shown on the final plan when any part of it is synthetic demo data.
export const DEMO_PLAN_DISCLAIMER =
  'Demo plan: produced in demo mode from synthetic data. No hospital, treatment, price, flight, hotel, ' +
  'service, booking or availability shown here is real.';

// An item is synthetic only when it says so (is_mock_data true, on the item or its
// provenance). Missing or false metadata is not synthetic; the global demo banner
// does not depend on this.
// Shown on every finished plan and on the planning page (WS-D): planning information only.
export const PLANNING_DISCLAIMER =
  'Planning information only, not medical advice. GoWell MY does not diagnose, give medical clearance or ' +
  'confirm fitness to fly. Ask your doctor and the hospital before you book or travel.';

// The finished plan is kept only in this browser tab's memory (no Firestore write, not
// saved to the account). Durable persistence is an open Owner decision (D-A0 / P7-OD-04).
export const PLAN_NOT_SAVED_NOTE =
  'This plan is kept only in this browser tab. It is not saved to your account and is lost if you reload, ' +
  'sign out or start a new plan.';

// The product name shown to users. Backend titles still carry the earlier internal
// name; only the displayed title is rewritten here (identifiers are unchanged).
export const PRODUCT_NAME = 'GoWell MY';
const brandTitle = (t: unknown): string => (isNonBlankText(t) ? t.replace(/\bGoCare\b/g, PRODUCT_NAME) : '');

export const isSynthetic = (item: unknown): boolean =>
  isObject(item) && (item.is_mock_data === true || (isObject(item.provenance) && item.provenance.is_mock_data === true));

export const MEDICAL_CONFIRM_NOTE =
  'Knowledge-base matches cover names only. Descriptions, prices, recovery times and availability need confirmation with the hospital.';

export const kbRecordDateNote = (date: string) => `seed record dated ${date}, not a verification date`;

const kbLabel = (ref: unknown): string | null => {
  if (!isObject(ref) || !isNonBlankText(ref.name)) return null;
  return isNonBlankText(ref.last_updated) && /^\d{4}-\d{2}-\d{2}$/.test(ref.last_updated)
    ? `${SOURCE_LABELS.kb} (${kbRecordDateNote(ref.last_updated)})`
    : SOURCE_LABELS.kb;
};

const known = (v: unknown) => isNonBlankText(v) && v.trim() !== 'Unknown';

export function medicalSources(option: unknown): SourceRow[] {
  const o: Loose = isObject(option) ? option : {};
  const synthetic = isObject(o.provenance) && o.provenance.is_mock_data === true;
  const match: Loose = isObject(o.catalogue_match) ? o.catalogue_match : {};
  // A missing value is Unknown even in a synthetic plan (E-5B B1): unknown is never
  // shown as synthetic.
  const named = (value: unknown, ref: unknown) =>
    !known(value) ? SOURCE_LABELS.unknown : synthetic ? SOURCE_LABELS.synthetic : kbLabel(ref) ?? SOURCE_LABELS.ai;
  const hasCost = formatMoney(o.estimated_cost) !== FALLBACK_MONEY;
  const hasDays = Number.isInteger(o.required_recovery_days) && o.required_recovery_days >= 0;
  return [
    { label: 'Facility name', value: named(o.clinic_name, match.hospital) },
    { label: 'Treatment name', value: named(o.treatment_name, match.treatment) },
    {
      label: 'Estimated cost',
      value: !hasCost ? AMOUNT_LABELS.unknown : synthetic ? AMOUNT_LABELS.synthetic : SOURCE_LABELS.estimate,
    },
    {
      label: 'Recovery days',
      value: !hasDays ? SOURCE_LABELS.unknown : synthetic ? SOURCE_LABELS.synthetic : SOURCE_LABELS.recovery,
    },
  ];
}

export interface OptionCardView {
  id: string;
  title: string;
  price: string;
  location: string;
  description: string;
  // E-4: every medical option. E-5B B1: flight, hotel and logistics options that are
  // synthetic demo data (absent otherwise).
  sources?: SourceRow[];
  sourceKind?: 'medical' | 'flight' | 'hotel' | 'logistics';
}

// E-5B B1: the source rows of a synthetic flight, hotel or logistics item. The price
// row says Unknown when there is no price, never "synthetic".
export function syntheticItemSources(item: unknown, price: unknown): SourceRow[] | undefined {
  if (!isSynthetic(item)) return undefined;
  return [
    { label: 'Source', value: SOURCE_LABELS.synthetic },
    { label: 'Price', value: formatMoney(price) !== FALLBACK_MONEY ? AMOUNT_LABELS.synthetic : AMOUNT_LABELS.unknown },
  ];
}

const withSources = (card: OptionCardView, kind: OptionCardView['sourceKind'], sources: SourceRow[] | undefined) =>
  sources ? { ...card, sources, sourceKind: kind } : card;

const isMedical = (o: Loose): o is MedicalPlanOption => 'clinic_name' in o;
const isFlight = (o: Loose): o is FlightOptionSummary => 'airline_names' in o || 'segments' in o;
const isHotel = (o: Loose): o is AccommodationOption => 'total_cost_estimate' in o || 'cost_per_night' in o;

// Logistics suggestions are free-form; take the first field that looks like a label.
const firstText = (o: Loose, keys: string[]) =>
  keys.map((k) => o[k]).find((v) => typeof v === 'string' && v.trim()) as string | undefined;

// The id a card's click sends as `selected_id`. The backend matches it with the same
// rule (main.py _frontend_card_id), so these expressions must not change: the C1 tests
// compare them with a frozen copy (test/support/oracle.mjs).
export function optionCardId(option: unknown, index: number): OptionCardView['id'] {
  const o: Loose = isObject(option) ? option : {};
  const fallbackId = `option-${index + 1}`;
  if (isMedical(o)) return o.id || o.clinic_name || fallbackId;
  if (isFlight(o)) return o.id || fallbackId;
  if (isHotel(o)) return o.id || o.name || fallbackId;
  return firstText(o, ['id', 'name', 'title', 'service_name']) || fallbackId;
}

// S6-B1: required_recovery_days is null when the planner gave no usable value.
export const RECOVERY_NOT_PROVIDED = 'Recovery period not provided';
const recoveryMissing = (days: unknown) => days === null || days === undefined;
const recoveryDescription = (days: unknown) =>
  recoveryMissing(days) ? RECOVERY_NOT_PROVIDED : `About ${days} days of recovery.`;
const recoveryDays = (days: unknown) => (recoveryMissing(days) ? RECOVERY_NOT_PROVIDED : `${days} days`);

export function toOptionCard(option: unknown, index: number): OptionCardView {
  const o: Loose = isObject(option) ? option : {};
  const id = optionCardId(option, index);

  if (isMedical(o)) {
    return {
      id,
      title: `${o.clinic_name}${o.treatment_name && o.treatment_name !== 'Unknown' ? ` · ${o.treatment_name}` : ''}`,
      price: formatMoney(o.estimated_cost),
      location: text(o.clinic_location),
      description: text(o.brief_description) || recoveryDescription(o.required_recovery_days),
      sources: medicalSources(o),
      sourceKind: 'medical',
    };
  }
  if (isFlight(o)) {
    return withSources({
      id,
      title: text(o.airline_names) || 'Flight',
      price: formatMoney(o.total_cost),
      location: text(o.segments_summary),
      description: [o.duration, o.layovers_description].filter(Boolean).join(' · '),
    }, 'flight', syntheticItemSources(o, o.total_cost));
  }
  if (isHotel(o)) {
    return withSources({
      id,
      title: isNonBlankText(o.name) ? o.name : 'Hotel name not provided',
      price: o.total_cost_estimate ? formatMoney(o.total_cost_estimate) : `${formatMoney(o.cost_per_night)} / night`,
      location: [o.location, o.city].filter(Boolean).join(', '),
      description: text(o.notes) || (Array.isArray(o.accessibility_features) ? o.accessibility_features.join(', ') : ''),
    }, 'hotel', syntheticItemSources(o, o.total_cost_estimate ?? o.cost_per_night));
  }
  const price = o.estimated_cost ?? o.cost ?? o.price ?? null;
  return withSources({
    id,
    title: firstText(o, ['name', 'title', 'service_name', 'activity', 'restaurant_name']) || `Option ${index + 1}`,
    price: formatMoney(price),
    location: firstText(o, ['location', 'address', 'city']) || '',
    description: firstText(o, ['description', 'notes', 'details', 'reason']) || '',
  }, 'logistics', syntheticItemSources(o, price));
}

// ---------------------------------------------------------------------------
// Final plan
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Budget (E-2 Budget Lite)
// ---------------------------------------------------------------------------
// The backend says whether the estimate covers the whole trip (budget_status) and
// where every amount comes from (value_class). Nothing here adds amounts up or
// converts currencies; an estimate is "complete" only when the backend says so.

export interface BudgetLineView {
  label: string;
  amount: string;
  source: string;
  counted: boolean;
  note: string;
}

export interface BudgetView {
  complete: boolean;
  statusLabel: string;
  headlineLabel: string;
  headline: string;
  comparison: string;
  missing: string[];
  lines: BudgetLineView[];
  notes: string[];
}

export const BUDGET_UNKNOWN = 'Not known yet';

const BUDGET_CATEGORY_LABELS: Record<string, string> = {
  medical: 'Treatment',
  flight: 'Outbound flight',
  accommodation: 'Accommodation',
  logistics: 'Local transport & transfers',
  insurance: 'Travel insurance',
};

const MISSING_LABELS: Record<string, string> = {
  medical: 'Treatment cost',
  flight: 'Outbound flight',
  accommodation: 'Accommodation',
  'return flight': 'Return flight (the flight search is one-way)',
};

export const VALUE_CLASS_LABELS: Record<string, string> = {
  ai_reported_unverified: AMOUNT_LABELS.ai,
  seed_range: 'GoWell MY knowledge-base seed data · general estimate, not a quote',
  system_estimate: 'GoWell MY estimate from a set daily rate',
  unknown: AMOUNT_LABELS.unknown,
  invalid: 'Not a valid amount',
};

const isMoney = (v: unknown): v is Money => isObject(v) && isFiniteNumber(v.amount) && isNonBlankText(v.currency);

// E-5B B1: which budget categories come from a synthetic item of the plan. Only the
// label changes; the backend's value_class and amounts are shown as they are.
type SyntheticCategories = Partial<Record<string, boolean>>;

function syntheticCategories(p: Loose): SyntheticCategories {
  return {
    medical: isSynthetic(p.medical_plan?.selected_plan),
    flight: isSynthetic(p.flights?.selected_flight),
    accommodation: isSynthetic(p.accommodation?.selected_accommodation),
  };
}

function budgetLine(c: unknown, synthetic: SyntheticCategories = {}): BudgetLineView | null {
  if (!isObject(c) || !isNonBlankText(c.category)) return null;
  const counted = c.counted_in_total === true;
  let amount = 'Unknown';
  if (isMoney(c.estimated_cost)) {
    amount = formatMoney(isObject(c.cost_range) ? c.cost_range : c.estimated_cost);
  } else if (isFiniteNumber(c.reported_amount)) {
    amount = `${fmt(c.reported_amount)} (currency not stated)`;
  }
  const vc = typeof c.value_class === 'string' ? c.value_class : '';
  let source = VALUE_CLASS_LABELS[vc] ?? 'Source not recorded';
  // An amount the assistant reported for a synthetic item is synthetic. Unknown,
  // invalid, knowledge-base and system estimates keep their own labels.
  if (vc === 'ai_reported_unverified' && synthetic[c.category] === true) source = AMOUNT_LABELS.synthetic;
  if (vc === 'seed_range' && isNonBlankText(c.source_date)) source += ` (${c.source_date})`;
  return {
    label: BUDGET_CATEGORY_LABELS[c.category] ?? c.category,
    amount,
    source,
    counted,
    note: text(c.notes),
  };
}

function budgetComparison(summary: Loose): string {
  const range = isObject(summary.budget_range) ? summary.budget_range : null;
  const budget = range && isFiniteNumber(range.max) && isNonBlankText(range.currency)
    ? formatMoney({ amount: range.max, currency: range.currency })
    : null;
  // The budget-OK sentence needs the backend's within_budget === true on a complete
  // estimate; true on an incomplete estimate only means the known costs fit so far.
  if (summary.within_budget === true && summary.budget_status === 'complete' && budget) {
    return `Within your budget of ${budget}.`;
  }
  if (summary.within_budget === false) {
    return budget ? `The known costs alone already exceed your budget of ${budget}.` : 'Over your budget.';
  }
  if (budget) return `Not yet comparable with your budget of ${budget}: the estimate is incomplete.`;
  return 'Not checked against a budget.';
}

export function toBudgetView(p: Loose): BudgetView {
  const summary: Loose = isObject(p.financial_summary) ? p.financial_summary : {};
  // Only the backend's explicit "complete" makes an estimate complete; older plans
  // without a status are not treated as complete.
  const complete = summary.budget_status === 'complete';
  const recorded = summary.budget_status === 'complete' || summary.budget_status === 'incomplete';
  const reported = isMoney(p.total_estimated_budget) ? p.total_estimated_budget
    : isMoney(summary.estimated_total) ? summary.estimated_total : null;
  // Plans saved before E-2 have no status and stored 0 whenever a cost was unknown:
  // that 0 is a placeholder, not a price (audit F-1). With a status, 0 is real.
  const total = !recorded && reported?.amount === 0 ? null : reported;
  const components: unknown[] = Array.isArray(summary.components) ? summary.components : [];
  const missing: string[] = (Array.isArray(summary.missing_components) ? summary.missing_components : [])
    .filter(isNonBlankText)
    .map((m: string) => MISSING_LABELS[m] ?? m);
  return {
    complete,
    statusLabel: complete ? 'Complete estimate' : recorded ? 'Incomplete estimate' : 'Completeness not recorded',
    headlineLabel: complete
      ? 'Indicative total (not a quote)'
      : total ? 'Known costs so far (incomplete)' : 'Total not available',
    headline: total ? formatMoney(total) : BUDGET_UNKNOWN,
    comparison: budgetComparison(summary),
    missing,
    lines: components.map((c) => budgetLine(c, syntheticCategories(p))).filter((l): l is BudgetLineView => l !== null),
    notes: (Array.isArray(summary.notes) ? summary.notes : []).filter(isNonBlankText),
  };
}

// ---------------------------------------------------------------------------
// Medical recovery (E-3)
// ---------------------------------------------------------------------------
// Shows the backend's recovery check (S6-B1, Strict A) exactly as decided. The
// outcome is never worked out here; a missing or unreadable check is "not checked".

export type RecoveryStatus = 'pass' | 'block' | 'incomplete' | 'not_checked';

export interface RecoveryView {
  status: RecoveryStatus;
  statusLabel: string;
  summary: string;
  rows: { label: string; value: string }[];
  basis: string;
  missing: string[];
  disclaimer: string;
  // true only for the backend's "pass"; block, incomplete and not_checked are not passed.
  passed: boolean;
  // RECOVERY_NOT_PASSED_NOTE for incomplete and not_checked, else ''.
  notPassedNote: string;
}

export const RECOVERY_STATUS_LABELS: Record<RecoveryStatus, string> = {
  pass: 'Trip dates fit the recovery period',
  block: 'Trip dates do not fit the recovery period',
  incomplete: 'Recovery check incomplete: information missing',
  not_checked: 'Recovery not checked',
};

export const RECOVERY_BASIS =
  'Recovery time available = return date − treatment date. The required recovery days come only from a ' +
  'reviewed recovery-evidence record for the selected treatment; the planning assistant\'s own estimate is ' +
  'never used. Without such a record the check is incomplete. The result is not clinically verified.';

export const EVIDENCE_LABEL = 'Recovery evidence';
export const SYNTHETIC_EVIDENCE_NOTE = 'synthetic demo/test value, not a medical source';
export const PLANNER_ESTIMATE_LABEL = 'Planning assistant estimate (not used)';

// E-3 / WS-D: an incomplete check is never a pass, and is said so in words.
export const RECOVERY_NOT_PASSED_NOTE =
  'Not passed: the trip dates could not be checked against a recovery period. Treat this plan as unchecked ' +
  'for recovery.';

export const RECOVERY_DISCLAIMER =
  'This compares your trip dates only. It is not medical clearance or fitness-to-fly advice: ask your doctor ' +
  'how long you need to recover before travelling.';

const NOT_ON_FILE = 'Not on file';
export const EARLIEST_RETURN_LABEL = 'Earliest return date this check accepts';
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const isoDate = (v: unknown): v is string =>
  typeof v === 'string' && ISO_DATE.test(v) && !Number.isNaN(Date.parse(`${v}T00:00:00Z`));
const isDays = (v: unknown): v is number => Number.isInteger(v) && (v as number) >= 0;
const days = (n: number) => `${n} day${n === 1 ? '' : 's'}`;

// Treatment date + required days, as a calendar date (UTC, no time zone shift).
// Matches S6-B1 exactly: the check passes iff (return - treatment) in days >=
// required days, i.e. iff return date >= this date. Informational only; the
// outcome shown always comes from the backend.
function earliestAcceptedReturn(treatment: string, required: number): string {
  const d = new Date(`${treatment}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + required);
  return d.toISOString().slice(0, 10);
}

// The backend already drops a check made for another plan. As a second guard, a
// check whose plan id differs from the selected plan's id is treated as no check.
// (A stopped plan may have no selected-plan section; then there is nothing to compare.)
export function recoveryForSelectedPlan(p: Loose): unknown {
  const check = p.medical_recovery;
  const selected = isObject(p.medical_plan) && isObject(p.medical_plan.selected_plan) ? p.medical_plan.selected_plan : null;
  if (isObject(check) && selected && isNonBlankText(check.medical_plan_id) && isNonBlankText(selected.id)
      && check.medical_plan_id !== selected.id) {
    return null;
  }
  return check;
}

export function toRecoveryView(raw: unknown): RecoveryView {
  const c: Loose = isObject(raw) ? raw : {};
  const outcome = c.outcome;
  if (outcome !== 'pass' && outcome !== 'block' && outcome !== 'incomplete') {
    return {
      status: 'not_checked',
      statusLabel: RECOVERY_STATUS_LABELS.not_checked,
      summary: 'No recovery check is available for this plan.',
      rows: [],
      basis: '',
      missing: [],
      disclaimer: RECOVERY_DISCLAIMER,
      passed: false,
      notPassedNote: RECOVERY_NOT_PASSED_NOTE,
    };
  }
  const date = (v: unknown) => (isoDate(v) ? v : NOT_ON_FILE);
  const rows = [
    { label: 'Treatment date', value: date(c.treatment_date) },
    { label: 'Departure date', value: date(c.departure_date) },
    { label: 'Return date', value: date(c.return_date) },
    { label: 'Required recovery', value: isDays(c.required_days) ? days(c.required_days) : NOT_ON_FILE },
    { label: 'Time after treatment', value: isDays(c.available_days) ? days(c.available_days) : NOT_ON_FILE },
  ];
  if (isoDate(c.treatment_date) && isDays(c.required_days)) {
    rows.push({ label: EARLIEST_RETURN_LABEL, value: earliestAcceptedReturn(c.treatment_date, c.required_days) });
  }
  // Strict Q6 provenance: which reviewed record gave the required days, if any.
  if (isNonBlankText(c.evidence_id)) {
    rows.push({
      label: EVIDENCE_LABEL,
      value: c.evidence_synthetic === true ? `${c.evidence_id} (${SYNTHETIC_EVIDENCE_NOTE})` : c.evidence_id,
    });
  } else if ('evidence_id' in c) {
    rows.push({ label: EVIDENCE_LABEL, value: 'None on file' });
  }
  if (isDays(c.planner_estimate_days)) {
    rows.push({ label: PLANNER_ESTIMATE_LABEL, value: days(c.planner_estimate_days) });
  }
  return {
    status: outcome,
    statusLabel: RECOVERY_STATUS_LABELS[outcome as RecoveryStatus],
    summary: text(c.message),
    rows,
    basis: RECOVERY_BASIS,
    missing: (Array.isArray(c.gaps) ? c.gaps : []).filter(isNonBlankText),
    disclaimer: RECOVERY_DISCLAIMER,
    passed: outcome === 'pass',
    notPassedNote: outcome === 'incomplete' ? RECOVERY_NOT_PASSED_NOTE : '',
  };
}

export interface PlanView {
  title: string;
  status: string;
  statusLabel: string;
  // The budget headline (budget.headline for plans from the backend).
  total: string;
  // null for plans saved in the older format.
  budget: BudgetView | null;
  // Always present: "not_checked" when the plan has no recovery check (older
  // formats, travel never reached, or a check made for another plan).
  recovery: RecoveryView;
  medical: {
    facility: string; treatment: string; location: string; recovery: string; cost: string; note: string;
    // E-4: where each detail comes from.
    sources: SourceRow[];
  } | null;
  // E-5B B1: `sources` holds a synthetic-data label when the item is synthetic, else [].
  flight: {
    airline: string; reference: string; from: string; to: string; departure: string; arrival: string; cost: string;
    sources: SourceRow[];
  } | null;
  hotel: {
    name: string; location: string; type: string; cost: string; checkIn: string; checkOut: string; sources: SourceRow[];
  } | null;
  logistics: { pickup: boolean; simCard: boolean; dietary: string[]; sources: SourceRow[] };
  nextSteps: string[];
  disclaimer: string;
  // E-5B B1: DEMO_PLAN_DISCLAIMER when any part of the plan is synthetic, else null.
  demoNotice: string | null;
}

const LOGISTICS_FIELDS = ['local_transport_suggestions', 'additional_local_services_suggestions',
  'dietary_recommendations', 'leisure_activity_suggestions'] as const;

function logisticsSynthetic(plan: unknown): boolean {
  if (!isObject(plan)) return false;
  const items: unknown[] = [plan.airport_pick_up_details, plan.sim_card_assistance_info,
    ...LOGISTICS_FIELDS.flatMap((f) => (Array.isArray(plan[f]) ? plan[f] : []))];
  return items.some(isSynthetic);
}

const STATUS_LABELS: Record<string, string> = {
  plan_finalized: 'Plan finalized',
  needs_review: 'Needs your review',
  draft: 'Incomplete',
  blocked: 'Not supported',
  failed: 'Could not be completed',
};

export const isFinalProposal = (raw: unknown): raw is FinalProposal =>
  isObject(raw) && 'medical_plan' in raw && 'financial_summary' in raw;

function fromProposal(p: FinalProposal): PlanView {
  const med = p.medical_plan?.selected_plan;
  const flight = p.flights?.selected_flight;
  const hotel = p.accommodation?.selected_accommodation;
  const logistics = p.logistics?.plan;
  const segments = flight?.segments ?? [];
  const first = segments[0];
  const last = segments[segments.length - 1];
  const budget = toBudgetView(p as Loose);
  const logisticsIsSynthetic = logisticsSynthetic(logistics);
  const anySynthetic = isSynthetic(med) || isSynthetic(flight) || isSynthetic(hotel) || logisticsIsSynthetic;

  return {
    title: brandTitle(p.document_title),
    status: p.status,
    statusLabel: STATUS_LABELS[p.status] ?? p.status,
    total: budget.headline,
    budget,
    recovery: toRecoveryView(recoveryForSelectedPlan(p as Loose)),
    medical: med
      ? {
          facility: med.clinic_name,
          treatment: med.treatment_name,
          location: med.clinic_location,
          recovery: recoveryDays(med.required_recovery_days),
          cost: formatMoney(med.estimated_cost),
          note: med.brief_description ?? '',
          sources: medicalSources(med),
        }
      : null,
    flight: flight
      ? {
          airline: flight.airline_names,
          reference: first ? `${first.carrier_code}${first.number}` : flight.id,
          from: first?.departure_iata ?? '—',
          to: last?.arrival_iata ?? '—',
          departure: first?.departure_time ?? 'TBD',
          arrival: last?.arrival_time ?? 'TBD',
          cost: formatMoney(flight.total_cost),
          sources: syntheticItemSources(flight, flight.total_cost) ?? [],
        }
      : null,
    hotel: hotel
      ? {
          name: hotel.name,
          location: [hotel.location, hotel.city].filter(Boolean).join(', '),
          type: hotel.accommodation_type ?? '',
          cost: formatMoney(hotel.total_cost_estimate),
          checkIn: 'TBD',
          checkOut: 'TBD',
          sources: syntheticItemSources(hotel, hotel.total_cost_estimate ?? hotel.cost_per_night) ?? [],
        }
      : null,
    logistics: {
      pickup: !!logistics?.airport_pick_up_details,
      simCard: !!logistics?.sim_card_assistance_info,
      dietary: (logistics?.dietary_recommendations ?? [])
        .map((d) => firstText(d as Loose, ['name', 'title', 'restaurant_name', 'description']))
        .filter((d): d is string => !!d),
      sources: logisticsIsSynthetic ? [{ label: 'Source', value: SOURCE_LABELS.synthetic }] : [],
    },
    nextSteps: p.next_steps,
    disclaimer: p.disclaimer,
    demoNotice: anySynthetic ? DEMO_PLAN_DISCLAIMER : null,
  };
}

// Plans saved before November 2026 used a flat, hand-built shape.
function fromLegacy(p: Loose): PlanView {
  const d = p.itinerary_details ?? {};
  const med = d.medical;
  const flt = d.flights;
  const acc = d.accommodations;
  const log = p.localLogistics ?? {};
  const status = String(p.status ?? 'plan_finalized').toLowerCase();

  return {
    title: brandTitle(p.document_title) || `Your ${PRODUCT_NAME} Plan`,
    status,
    statusLabel: STATUS_LABELS[status] ?? status.replace(/_/g, ' '),
    total: formatMoney(p.total_estimated_budget_usd),
    budget: null,
    // The older format never had a recovery check: say so explicitly (E-3 fix).
    recovery: toRecoveryView(null),
    medical: med
      ? {
          facility: med.hospital_name,
          treatment: med.procedure_name,
          location: '',
          recovery: med.recovery_period,
          cost: formatMoney(med.estimated_cost_usd),
          note: med.clinical_note ?? '',
          // The older format carried no source information at all.
          sources: [{ label: 'Source', value: SOURCE_LABELS.legacy }],
        }
      : null,
    flight: flt
      ? {
          airline: flt.airline,
          reference: flt.flight_number,
          from: flt.origin_iata,
          to: flt.destination_iata,
          departure: flt.departure_time || 'TBD',
          arrival: flt.arrival_time || 'TBD',
          cost: formatMoney(flt.estimated_cost_usd),
          sources: [],
        }
      : null,
    hotel: acc
      ? {
          name: acc.hotel_name,
          location: acc.location,
          type: acc.room_type,
          cost: formatMoney(acc.estimated_cost_usd),
          checkIn: acc.check_in_date || 'TBD',
          checkOut: acc.check_out_date || 'TBD',
          sources: [],
        }
      : null,
    logistics: {
      pickup: log.airportPickupService === 'yes',
      simCard: log.localSimCardAssistance === 'yes',
      dietary: log.specificDietaryPreferences ?? [],
      sources: [],
    },
    nextSteps: p.next_steps ?? [],
    disclaimer: p.disclaimer ?? '',
    demoNotice: null,
  };
}

export function toPlanView(raw: unknown): PlanView | null {
  if (!isObject(raw)) return null;
  return isFinalProposal(raw) ? fromProposal(raw) : fromLegacy(raw);
}
