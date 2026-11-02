// frontend/types/agent.ts
//
// Backend contract types live in ./generated/contract.ts (regenerate with
// `npm run gen:types`). This file only holds UI-side types.
export type {
  FinalProposal,
  InterruptPayload,
  NextStepRequest,
  StreamEvent,
} from './generated/contract';

export type InterruptData = import('./generated/contract').InterruptPayload;

export interface ChatMessage {
  id: number;
  sender: 'user' | 'agent';
  content: string;
  is_streaming?: boolean;
}

// What the profile page stores in Firestore. The backend accepts this shape
// and maps it onto UserProfile (see UserProfile.from_legacy).
export interface ProfileFormData {
  profilePhotoUrl?: string;
  isPersonalizationEnabled?: boolean;
  nationality: string;
  medicalPurpose: string;
  estimatedBudget: number | string;
  originCity: string;
  dietaryNeeds: string[];
  accessibilityNeeds: string[];
  medicalAllergies: string[];
  medicalHistory?: string;
}

// A saved planning session as listed on the history page.
export interface SavedSession {
  id: string;
  timestamp?: { toDate?: () => Date } | null;
  final_report?: unknown;
}

export type UserDecision =
  | { type: 'select'; selected_id: string; display_name?: string }
  | { type: 'redo'; target_node: 'medical_dept' | 'travel_dept' | 'logistics_dept'; supplemental_input?: string };
