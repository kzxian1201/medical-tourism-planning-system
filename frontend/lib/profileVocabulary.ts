// frontend/lib/profileVocabulary.ts
// Profile pick-list vocabulary (final architecture sprint, 2026-12-04).
//
// These are the user's own needs and intents: generic specialties, procedure names and accessibility needs. They are
// project-authored input terms, not records about providers, and make no claim that any provider offers them.
// Until 2026-12-04 the profile page built these lists from the seed files ai_service/src/data/treatments.json and
// accommodations.json. Those records are quarantined from live use (QUARANTINED_PENDING_RIGHTS, backend
// policies/runtime_record_register.json), and one derived option named an excluded provider ("Shuttle to ..."), so
// the page no longer imports seed data. No provider or property name may appear here
// (frontend/test/f1_profile_vocabulary.test.mjs).

export interface PickOption { value: string; label: string }

const asOptions = (values: readonly string[]): PickOption[] => values.map((v) => ({ value: v, label: v }));

// Values and order kept identical to the previous lists so saved profiles still match their options.
export const MEDICAL_SPECIALTIES = [
  'Cardiac Surgery', 'Cardiology', 'Orthopedics', 'Fertility', 'Gynecology', 'Plastic Surgery', 'Preventive Medicine',
] as const;

export const TREATMENT_TYPES = [
  'Heart Bypass Surgery (CABG)', 'Knee Replacement Surgery', 'In Vitro Fertilization (IVF)', 'Rhinoplasty',
  'Premium Health Screening',
] as const;

// Generic needs only. Removed from the seed-derived list: one option naming a provider and one describing a single
// property's facility.
export const ACCESSIBILITY_NEEDS = [
  'Wheelchair accessible', 'Medical Concierge', 'Spacious rooms', 'Kitchenette', 'Accessible rooms', 'Elevator access',
  'Wheelchair ramp', 'Buggy service', 'Large Bathrooms', 'Serviced Apartment', 'Ground floor access', 'Spacious layout',
  'City center access',
] as const;

export const MEDICAL_PURPOSE_OPTIONS: PickOption[] = [...asOptions(MEDICAL_SPECIALTIES), ...asOptions(TREATMENT_TYPES)];
export const ACCESSIBILITY_OPTIONS: PickOption[] = asOptions(ACCESSIBILITY_NEEDS);
