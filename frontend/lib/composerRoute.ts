// frontend/lib/composerRoute.ts
// What a message typed into the Concierge composer is sent as, given the pause the plan
// is at. Extracted from pages/plan/index.tsx so it can be tested without Next.js.
//
// - No pause: an ordinary message (a new request).
// - A pause with options: the composer is closed. Free text is never a choice; the
//   traveller selects or regenerates in the workspace (R3).
// - Travel step paused with no options (missing departure city or dates): the text is
//   added to that step and the step is run again ({type:'redo', target_node:'travel_dept'}).
// - Logistics step paused with no options (no needs given): the same for 'logistics_dept'.
// - Budget stop (medical step, no options; W2-3): the run ended because the profile
//   budget can't be used. Typed text cannot fix that: the plan keeps the profile copy it
//   started with, so the fix is the Profile page and then a new plan. The composer is
//   closed. It used to send the text as a logistics redo, which the backend refuses
//   (REDO_AT_BUDGET_STOP) and which could never apply to the medical step.
import type { InterruptData } from '../types/agent';

export type ComposerRoute =
  | { kind: 'message' }
  | { kind: 'redo'; target_node: 'travel_dept' | 'logistics_dept' }
  | { kind: 'closed'; reason: 'choose' | 'budget' };

type Pause = Pick<InterruptData, 'planning_type' | 'output'> | null | undefined;

export const isEmptyPause = (pause: Pause): boolean =>
  !!pause && (!pause.output || pause.output.length === 0);

export function composerRoute(pause: Pause): ComposerRoute {
  if (!pause) return { kind: 'message' };
  if (!isEmptyPause(pause)) return { kind: 'closed', reason: 'choose' };
  if (pause.planning_type === 'medical_plans') return { kind: 'closed', reason: 'budget' };
  if (pause.planning_type === 'travel_arrangements') return { kind: 'redo', target_node: 'travel_dept' };
  return { kind: 'redo', target_node: 'logistics_dept' };
}

/** The exact string sent to the backend for a composer submission (payload shapes unchanged). */
export function composerPayload(route: ComposerRoute, text: string): { userInput: string; isResume: boolean } | null {
  if (route.kind === 'closed') return null;
  if (route.kind === 'redo') {
    return {
      userInput: JSON.stringify({ type: 'redo', target_node: route.target_node, supplemental_input: text }),
      isResume: true,
    };
  }
  return { userInput: text, isResume: false };
}
