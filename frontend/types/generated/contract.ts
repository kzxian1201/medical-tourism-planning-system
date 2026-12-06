/* Generated from the backend pydantic models (scripts/gen_frontend_types.py). Do not edit by hand. */

/**
 * Whether the estimate covers the whole trip (E-2, owner decision D-14).
 *
 * COMPLETE: every required cost (treatment, outbound and return flight,
 * accommodation) is counted, in one currency. INCOMPLETE: at least one is not.
 * A summary without a status (older data) must be read as INCOMPLETE.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "BudgetStatus".
 */
export type BudgetStatus = "complete" | "incomplete";
/**
 * Where an amount comes from (E-2, owner decisions D-3 and D-4).
 *
 * There is deliberately no "verified" class: no price in GoCare is checked
 * against a provider quote yet.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "BudgetValueClass".
 */
export type BudgetValueClass = "ai_reported_unverified" | "seed_range" | "system_estimate" | "unknown" | "invalid";
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "RecoveryRule".
 */
export type RecoveryRule =
  | "recovery_window_ok"
  | "medical_plan_missing"
  | "treatment_date_missing"
  | "treatment_date_invalid"
  | "departure_date_missing"
  | "departure_date_invalid"
  | "return_date_missing"
  | "return_date_invalid"
  | "recovery_days_unavailable"
  | "recovery_evidence_unavailable"
  | "trip_date_range_invalid"
  | "treatment_outside_trip"
  | "recovery_window_short";
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "RecoveryOutcome".
 */
export type RecoveryOutcome = "pass" | "block" | "incomplete";
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "ProposalStatus".
 */
export type ProposalStatus = "draft" | "plan_finalized" | "needs_review" | "blocked" | "failed";
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "StreamEvent".
 */
export type StreamEvent = StatusEvent | TokenEvent | InterruptEvent | InterruptedEvent | ResultEvent | ErrorEvent;
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "OperationStatus".
 */
export type OperationStatus = "success" | "partial" | "failed" | "blocked";

/**
 * Everything the frontend sends or receives. Not used at runtime.
 */
export interface FrontendContract {
  interrupt: InterruptPayload;
  proposal: FinalProposal;
  proposals: FinalProposal[];
  request: NextStepRequest;
  stream_event: StreamEvent;
  user_profile: UserProfile;
}
/**
 * What the user is being asked to choose or fill in.
 *
 * An empty `output` means we need more details from the user before this
 * step can run; `message` says what is missing or why we stopped.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "InterruptPayload".
 */
export interface InterruptPayload {
  medical_stop: ("budget" | "city_mismatch") | null;
  message: string | null;
  output: (
    | MedicalPlanOption
    | FlightOptionSummary
    | AccommodationOption
    | {
        [k: string]: unknown;
      }
  )[];
  planning_type: "medical_plans" | "travel_arrangements" | "travel_logistics";
  recovery_stop: ("incomplete" | "block") | null;
}
/**
 * A candidate medical treatment plan.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "MedicalPlanOption".
 */
export interface MedicalPlanOption {
  brief_description: string | null;
  clinic_location: string;
  clinic_name: string;
  estimated_cost: MoneyRange | null;
  full_hospital_details: HospitalDetails;
  full_treatment_details: {
    [k: string]: unknown;
  };
  id: string | null;
  image_url: string | null;
  provenance: DataProvenance | null;
  required_recovery_days: number | null;
  supporting_evidence_ids: string[];
  treatment_name: string;
  visa_notes: string | null;
}
/**
 * Represents a monetary range.
 *
 * Invariants:
 *     min >= 0
 *     max >= 0
 *     min <= max
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "MoneyRange".
 */
export interface MoneyRange {
  currency: string;
  max: number;
  min: number;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "HospitalDetails".
 */
export interface HospitalDetails {
  certifications: string[];
  hospital_type: string;
  international_services: string[];
  key_specializations: string[];
}
/**
 * Provenance attached to important facts/recommendations.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "DataProvenance".
 */
export interface DataProvenance {
  /**
   * Authority/reliability of the source.
   */
  authority_score: number;
  /**
   * Confidence level from 0 to 1.
   */
  confidence_score: number;
  /**
   * Whether this data came from mock/fallback data.
   */
  is_mock_data: boolean;
  /**
   * Origin of the data.
   */
  source: string;
  /**
   * Direct source URL if available.
   */
  source_url: string | null;
  /**
   * UTC time when the data was obtained.
   */
  timestamp: string;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "FlightOptionSummary".
 */
export interface FlightOptionSummary {
  airline_names: string;
  duration: string;
  id: string;
  layovers_description: string | null;
  notes: string | null;
  provenance: DataProvenance | null;
  segments: FlightSegmentSummary[];
  segments_summary: string;
  total_cost: Money | null;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "FlightSegmentSummary".
 */
export interface FlightSegmentSummary {
  arrival_iata: string;
  arrival_time: string;
  carrier_code: string;
  departure_iata: string;
  departure_time: string;
  duration: string;
  number: string;
  number_of_stops: number;
}
/**
 * A single monetary amount.
 *
 * Monetary values are represented numerically internally.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "Money".
 */
export interface Money {
  amount: number;
  currency: string;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "AccommodationOption".
 */
export interface AccommodationOption {
  accessibility_features: string[];
  accommodation_type: string | null;
  availability: string;
  booking_link: string | null;
  city: string;
  contact_info: string | null;
  cost_per_night: Money | null;
  country: string;
  id: string;
  image_url: string | null;
  location: string;
  name: string;
  nearby_landmarks: string[];
  notes: string;
  pet_friendly: boolean;
  provenance: DataProvenance | null;
  star_rating: number | null;
  total_cost_estimate: Money | null;
  with_kitchen: boolean;
}
/**
 * Final boundary of the planning workflow.
 *
 * Nothing should be presented to the frontend as a
 * finalized medical tourism plan without passing through
 * this model.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "FinalProposal".
 */
export interface FinalProposal {
  accommodation: AccommodationSection;
  disclaimer: string;
  document_title: string;
  evidence_ids: string[];
  financial_summary: FinancialSummary;
  flights: FlightSection;
  human_approval_granted: boolean;
  human_approval_required: boolean;
  logistics: LogisticsSection;
  medical_plan: MedicalPlanSection;
  medical_recovery: MedicalRecoveryCheck | null;
  next_steps: string[];
  status: ProposalStatus;
  total_estimated_budget: Money | null;
  verification_passed: boolean;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "AccommodationSection".
 */
export interface AccommodationSection {
  alternatives: AccommodationOption[];
  selected_accommodation: AccommodationOption | null;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "FinancialSummary".
 */
export interface FinancialSummary {
  budget_range: MoneyRange | null;
  budget_status: BudgetStatus | null;
  components: BudgetComponent[];
  currency: string;
  estimated_total: Money | null;
  missing_components: string[];
  notes: string[];
  within_budget: boolean | null;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "BudgetComponent".
 */
export interface BudgetComponent {
  category: string;
  cost_range: MoneyRange | null;
  counted_in_total: boolean | null;
  currency_established: boolean | null;
  estimated_cost: Money | null;
  notes: string | null;
  reported_amount: number | null;
  required: boolean | null;
  source: string | null;
  source_date: string | null;
  value_class: BudgetValueClass | null;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "FlightSection".
 */
export interface FlightSection {
  alternatives: FlightOptionSummary[];
  selected_flight: FlightOptionSummary | null;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "LogisticsSection".
 */
export interface LogisticsSection {
  plan: TravelLogisticsOutput | null;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "TravelLogisticsOutput".
 */
export interface TravelLogisticsOutput {
  additional_local_services_suggestions: {
    [k: string]: unknown;
  }[];
  airport_pick_up_details: TransportOption | null;
  dietary_recommendations: {
    [k: string]: unknown;
  }[];
  error: string | null;
  leisure_activity_suggestions: {
    [k: string]: unknown;
  }[];
  local_transport_suggestions: TransportOption[];
  message: string;
  sim_card_assistance_info: {
    [k: string]: unknown;
  } | null;
  status: "success" | "partial" | "failed" | "blocked";
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "TransportOption".
 */
export interface TransportOption {
  accessibility_features: string[];
  city: string;
  contact_info: string | null;
  country: string;
  estimated_cost_per_transfer: Money | null;
  id: string;
  notes: string;
  provenance: DataProvenance | null;
  provider: string;
  service_name: string;
  type: string;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "MedicalPlanSection".
 */
export interface MedicalPlanSection {
  alternatives: MedicalPlanOption[];
  selected_plan: MedicalPlanOption | null;
}
/**
 * The result of check_medical_recovery(). System-owned; never model output.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "MedicalRecoveryCheck".
 */
export interface MedicalRecoveryCheck {
  available_days: number | null;
  departure_date: string | null;
  evidence_id: string | null;
  evidence_source: string | null;
  evidence_synthetic: boolean;
  field: string | null;
  gap_rules: RecoveryRule[];
  gaps: string[];
  medical_plan_id: string | null;
  message: string;
  outcome: RecoveryOutcome;
  planner_estimate_days: number | null;
  required_days: number | null;
  return_date: string | null;
  rule: RecoveryRule;
  treatment_date: string | null;
  treatment_entity_id: string | null;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "NextStepRequest".
 */
export interface NextStepRequest {
  chat_history?: unknown[];
  current_stage?: string | null;
  session_id: string;
  session_state?: {
    [k: string]: unknown;
  };
  status?: string | null;
  user_id?: string | null;
  user_input: string;
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "StatusEvent".
 */
export interface StatusEvent {
  content: string;
  type: "status";
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "TokenEvent".
 */
export interface TokenEvent {
  content: string;
  type: "token";
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "InterruptEvent".
 */
export interface InterruptEvent {
  data: InterruptPayload;
  type: "interrupt";
}
/**
 * The last run stopped inside this step, so there is nothing to choose yet (NF-25).
 *
 * The step is run again with an ordinary redo; nothing was approved or skipped.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "InterruptedEvent".
 */
export interface InterruptedEvent {
  content: string;
  step: "medical_dept";
  type: "interrupted";
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "ResultEvent".
 */
export interface ResultEvent {
  data: FinalProposal;
  type: "result";
}
/**
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "ErrorEvent".
 */
export interface ErrorEvent {
  content: string;
  type: "error";
}
/**
 * Single source of truth for user identity,
 * long-term preferences and current trip context.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "UserProfile".
 */
export interface UserProfile {
  age: number | null;
  current_trip: TripContext | null;
  is_new_user: boolean;
  medical_history: string[];
  name: string;
  nationality: string;
  past_trips: {
    [k: string]: unknown;
  }[];
  planner_feedback: string;
  preferences: UserPreferences;
  session_id: string;
  user_id: string;
}
/**
 * Session-specific trip information.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "TripContext".
 */
export interface TripContext {
  airport_pick_up_required: boolean;
  departure_date: string | null;
  destination_country: string | null;
  estimated_budget: unknown;
  medical_destination_city: string | null;
  medical_purpose: string | null;
  num_guests: number;
  origin_city: string | null;
  return_date: string | null;
  sim_card_needed: boolean;
  travel_date_flexibility: string | null;
  treatment_date: string | null;
  treatment_urgency: string | null;
  visa_assistance_required: boolean;
}
/**
 * Long-term user preferences.
 *
 * This interface was referenced by `FrontendContract`'s JSON-Schema
 * via the `definition` "UserPreferences".
 */
export interface UserPreferences {
  accessibility_needs: string[];
  dietary_needs: string[];
  immediate_context: string | null;
  leisure_interests: string[];
  medical_allergies: string[];
  preferred_airlines: string[];
  preferred_hotel_tier: string;
  preferred_language: string;
  travel_class_preference: string;
}
