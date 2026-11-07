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

export function formatMoney(value: Money | MoneyRange | number | string | null | undefined): string {
  if (value === null || value === undefined || value === '') return 'N/A';
  if (typeof value === 'number') return `USD ${fmt(value)}`;
  if (typeof value === 'string') return value;
  if ('amount' in value) return `${value.currency ?? 'USD'} ${fmt(value.amount)}`;
  if ('min' in value && 'max' in value) {
    const cur = value.currency ?? 'USD';
    return value.min === value.max ? `${cur} ${fmt(value.min)}` : `${cur} ${fmt(value.min)} – ${fmt(value.max)}`;
  }
  return 'N/A';
}

// ---------------------------------------------------------------------------
// Option cards (interrupts)
// ---------------------------------------------------------------------------

export interface OptionCardView {
  id: string;
  title: string;
  price: string;
  location: string;
  description: string;
}

const isMedical = (o: Loose): o is MedicalPlanOption => 'clinic_name' in o;
const isFlight = (o: Loose): o is FlightOptionSummary => 'airline_names' in o || 'segments' in o;
const isHotel = (o: Loose): o is AccommodationOption => 'total_cost_estimate' in o || 'cost_per_night' in o;

// Logistics suggestions are free-form; take the first field that looks like a label.
const firstText = (o: Loose, keys: string[]) =>
  keys.map((k) => o[k]).find((v) => typeof v === 'string' && v.trim()) as string | undefined;

export function toOptionCard(option: unknown, index: number): OptionCardView {
  const o: Loose = isObject(option) ? option : {};
  const fallbackId = `option-${index + 1}`;

  if (isMedical(o)) {
    return {
      id: o.id || o.clinic_name || fallbackId,
      title: `${o.clinic_name}${o.treatment_name && o.treatment_name !== 'Unknown' ? ` · ${o.treatment_name}` : ''}`,
      price: formatMoney(o.estimated_cost),
      location: o.clinic_location,
      description: o.brief_description || `About ${o.required_recovery_days} days of recovery.`,
    };
  }
  if (isFlight(o)) {
    return {
      id: o.id || fallbackId,
      title: o.airline_names || 'Flight',
      price: formatMoney(o.total_cost),
      location: o.segments_summary || '',
      description: [o.duration, o.layovers_description].filter(Boolean).join(' · '),
    };
  }
  if (isHotel(o)) {
    return {
      id: o.id || o.name || fallbackId,
      title: o.name,
      price: o.total_cost_estimate ? formatMoney(o.total_cost_estimate) : `${formatMoney(o.cost_per_night)} / night`,
      location: [o.location, o.city].filter(Boolean).join(', '),
      description: o.notes || o.accessibility_features?.join(', ') || '',
    };
  }
  return {
    id: firstText(o, ['id', 'name', 'title', 'service_name']) || fallbackId,
    title: firstText(o, ['name', 'title', 'service_name', 'activity', 'restaurant_name']) || `Option ${index + 1}`,
    price: formatMoney(o.estimated_cost ?? o.cost ?? o.price ?? null),
    location: firstText(o, ['location', 'address', 'city']) || '',
    description: firstText(o, ['description', 'notes', 'details', 'reason']) || '',
  };
}

// ---------------------------------------------------------------------------
// Final plan
// ---------------------------------------------------------------------------

export interface PlanView {
  title: string;
  status: string;
  statusLabel: string;
  total: string;
  medical: { facility: string; treatment: string; location: string; recovery: string; cost: string; note: string } | null;
  flight: { airline: string; reference: string; from: string; to: string; departure: string; arrival: string; cost: string } | null;
  hotel: { name: string; location: string; type: string; cost: string; checkIn: string; checkOut: string } | null;
  logistics: { pickup: boolean; simCard: boolean; dietary: string[] };
  nextSteps: string[];
  disclaimer: string;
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

  return {
    title: p.document_title,
    status: p.status,
    statusLabel: STATUS_LABELS[p.status] ?? p.status,
    total: formatMoney(p.total_estimated_budget),
    medical: med
      ? {
          facility: med.clinic_name,
          treatment: med.treatment_name,
          location: med.clinic_location,
          recovery: `${med.required_recovery_days} days`,
          cost: formatMoney(med.estimated_cost),
          note: med.brief_description ?? '',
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
        }
      : null,
    logistics: {
      pickup: !!logistics?.airport_pick_up_details,
      simCard: !!logistics?.sim_card_assistance_info,
      dietary: (logistics?.dietary_recommendations ?? [])
        .map((d) => firstText(d as Loose, ['name', 'title', 'restaurant_name', 'description']))
        .filter((d): d is string => !!d),
    },
    nextSteps: p.next_steps,
    disclaimer: p.disclaimer,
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
    title: p.document_title || 'Your GoCare Plan',
    status,
    statusLabel: STATUS_LABELS[status] ?? status.replace(/_/g, ' '),
    total: formatMoney(p.total_estimated_budget_usd),
    medical: med
      ? {
          facility: med.hospital_name,
          treatment: med.procedure_name,
          location: '',
          recovery: med.recovery_period,
          cost: formatMoney(med.estimated_cost_usd),
          note: med.clinical_note ?? '',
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
        }
      : null,
    logistics: {
      pickup: log.airportPickupService === 'yes',
      simCard: log.localSimCardAssistance === 'yes',
      dietary: log.specificDietaryPreferences ?? [],
    },
    nextSteps: p.next_steps ?? [],
    disclaimer: p.disclaimer ?? '',
  };
}

export function toPlanView(raw: unknown): PlanView | null {
  if (!isObject(raw)) return null;
  return isFinalProposal(raw) ? fromProposal(raw) : fromLegacy(raw);
}
