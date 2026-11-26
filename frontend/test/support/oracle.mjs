// frontend/test/support/oracle.mjs
// FROZEN card-id oracle (design v2, G1). A verbatim copy of the id expressions of the recovered
// frontend/lib/planView.ts (sha256 4edc8ba5c1f773d98cb97b363246cfc2da5f887f10af8db42a90b288bbb2d259):
//   L17 isObject, L45-47 type tests, L50-51 firstText, L55 fallbackId, L59, L68, L77, L85 ids.
// DO NOT EDIT. If the frontend id rule ever changes, the tests comparing against this file must fail.
const isObject = (v) => typeof v === 'object' && v !== null;
const firstText = (o, keys) =>
  keys.map((k) => o[k]).find((v) => typeof v === 'string' && v.trim());

export function oracleCardId(option, index) {
  const o = isObject(option) ? option : {};
  const fallbackId = `option-${index + 1}`;
  if ('clinic_name' in o) return o.id || o.clinic_name || fallbackId;
  if ('airline_names' in o || 'segments' in o) return o.id || fallbackId;
  if ('total_cost_estimate' in o || 'cost_per_night' in o) return o.id || o.name || fallbackId;
  return firstText(o, ['id', 'name', 'title', 'service_name']) || fallbackId;
}
