// frontend/test/support/seeded.mjs
// Deterministic JSON-compatible data for property tests (design v2 G4: JSON data only).
// Every generated value goes through JSON.parse(JSON.stringify(...)), so it is exactly what the
// frontend can receive from the SSE stream or from Firestore document data.
export function rng(seed) {                       // mulberry32
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const JSON_VALUES = [
  null, true, false, 0, -1, 1.5, 7, 1e21, '', ' ', 'x', '5', 'Unknown', 'KL Ortho',
  [], ['x'], [1, null], ['ramp', 'wifi'], [{ name: 'Halal' }],
  {}, { amount: null }, { amount: 12 }, { amount: '12' }, { amount: 5, currency: 'MYR' }, { amount: 5, currency: '' },
  { min: 1, max: 2 }, { min: 5, max: 1 }, { min: null, max: null }, { en: 'x' }, { a: { b: [1] } },
];

export const CARD_KEYS = [
  'id', 'name', 'title', 'service_name', 'activity', 'restaurant_name', 'clinic_name', 'clinic_location',
  'treatment_name', 'required_recovery_days', 'brief_description', 'estimated_cost', 'cost', 'price',
  'airline_names', 'segments', 'segments_summary', 'duration', 'layovers_description', 'total_cost',
  'cost_per_night', 'total_cost_estimate', 'location', 'city', 'address', 'notes', 'details', 'reason',
  'accessibility_features', 'description',
];

const pickFrom = (r) => (list) => list[Math.floor(r() * list.length)];

/** n interrupt-option items: mostly objects with 1-6 card keys, some non-objects. */
export function jsonOptionItems(n, seed) {
  const r = rng(seed); const pick = pickFrom(r); const out = [];
  for (let i = 0; i < n; i++) {
    if (r() < 0.03) { out.push(pick([null, 'text', 5, true, []])); continue; }
    const item = {};
    for (let k = 1 + Math.floor(r() * 6); k > 0; k--) item[pick(CARD_KEYS)] = pick(JSON_VALUES);
    out.push(item);
  }
  return JSON.parse(JSON.stringify(out));
}

const STATUSES = ['plan_finalized', 'needs_review', 'draft', 'blocked', 'failed', 'Plan_Finalized', 'on_hold'];

/** n saved-plan documents: half FinalProposal-shaped, half legacy-shaped, any JSON value in any field. */
export function jsonPlanDocs(n, seed) {
  const r = rng(seed); const pick = pickFrom(r);
  const any = () => pick(JSON_VALUES);
  const maybe = (make) => (r() < 0.7 ? make() : any());
  const obj = (keys) => { const o = {}; for (const k of keys) if (r() < 0.7) o[k] = any(); return o; };
  const out = [];
  for (let i = 0; i < n; i++) {
    if (r() < 0.5) {
      out.push({
        medical_plan: maybe(() => ({ selected_plan: maybe(() => obj(['clinic_name', 'treatment_name', 'clinic_location',
          'required_recovery_days', 'estimated_cost', 'brief_description'])) })),
        financial_summary: any(),
        status: r() < 0.5 ? pick(STATUSES) : any(),
        document_title: any(),
        total_estimated_budget: any(),
        flights: maybe(() => ({ selected_flight: maybe(() => ({ ...obj(['id', 'airline_names', 'total_cost']),
          segments: maybe(() => [obj(['carrier_code', 'number', 'departure_iata', 'arrival_iata', 'departure_time',
            'arrival_time'])]) })) })),
        accommodation: maybe(() => ({ selected_accommodation: maybe(() => obj(['name', 'location', 'city',
          'accommodation_type', 'cost_per_night', 'total_cost_estimate'])) })),
        logistics: maybe(() => ({ plan: maybe(() => obj(['airport_pick_up_details', 'sim_card_assistance_info',
          'dietary_recommendations'])) })),
        next_steps: r() < 0.5 ? ['Book flights', 'Pack'] : any(),
        disclaimer: any(),
      });
    } else {
      out.push({
        document_title: any(),
        status: r() < 0.5 ? pick(STATUSES) : any(),
        total_estimated_budget_usd: any(),
        itinerary_details: maybe(() => ({
          medical: maybe(() => obj(['hospital_name', 'procedure_name', 'recovery_period', 'estimated_cost_usd', 'clinical_note'])),
          flights: maybe(() => obj(['airline', 'flight_number', 'origin_iata', 'destination_iata', 'departure_time',
            'arrival_time', 'estimated_cost_usd'])),
          accommodations: maybe(() => obj(['hotel_name', 'location', 'room_type', 'estimated_cost_usd',
            'check_in_date', 'check_out_date'])),
        })),
        localLogistics: maybe(() => obj(['airportPickupService', 'localSimCardAssistance', 'specificDietaryPreferences'])),
        next_steps: any(),
        disclaimer: any(),
      });
    }
  }
  return JSON.parse(JSON.stringify(out));
}
