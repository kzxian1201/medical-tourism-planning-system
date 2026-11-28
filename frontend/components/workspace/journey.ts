// frontend/components/workspace/journey.ts
// The seven-step journey is a presentation model only (doc 05 §2). Step states are
// derived from what this browser tab actually knows: the paused step (interrupt
// planning_type), the recovery stop flag, the final report, and the selections the
// traveller made in this tab. Nothing here is sent to or stored by the backend.
import type { InterruptData } from '../../types/agent';

export type StepState = 'not_started' | 'current' | 'working' | 'decided' | 'needs_input' | 'stopped' | 'ready' | 'later';

export interface JourneyStep {
  id: 'overview' | 'requirements' | 'treatment' | 'review' | 'travel' | 'logistics' | 'final';
  title: string;
  state: StepState;
  note: string;
}

export type PlanningType = InterruptData['planning_type'];

export interface JourneyInput {
  hasMessages: boolean;
  isWorking: boolean;
  requirementsReady: boolean;
  interrupt: InterruptData | null;
  decided: ReadonlySet<PlanningType>;
  hasFinalReport: boolean;
}

const STATE_NOTES: Record<StepState, string> = {
  not_started: 'Not started',
  current: 'Your choice is needed',
  working: 'Working on it',
  decided: 'Chosen in this tab',
  needs_input: 'Needs your input',
  stopped: 'Stopped',
  ready: 'Ready',
  later: 'Checked as your plan comes together',
};

const ORDER: PlanningType[] = ['medical_plans', 'travel_arrangements', 'travel_logistics'];

export function deriveJourney(input: JourneyInput): JourneyStep[] {
  const { interrupt, decided, isWorking, hasFinalReport } = input;
  const paused = interrupt?.planning_type ?? null;
  const emptyPause = !!interrupt && (!interrupt.output || interrupt.output.length === 0);
  const recoveryStop = interrupt?.recovery_stop ?? null;
  const budgetStop = paused === 'medical_plans' && emptyPause;
  // While working, the step being worked on is the first one not chosen yet.
  const workingOn = isWorking && !interrupt ? ORDER.find((t) => !decided.has(t)) ?? null : null;

  const optionStep = (type: PlanningType): StepState => {
    if (hasFinalReport) return decided.has(type) ? 'decided' : 'not_started';
    if (paused === type) {
      if (recoveryStop && type === 'travel_arrangements') return emptyPause ? 'stopped' : 'current';
      if (type === 'medical_plans' && budgetStop) return 'not_started';
      return emptyPause ? 'needs_input' : 'current';
    }
    if (decided.has(type)) return 'decided';
    if (workingOn === type) return 'working';
    return 'not_started';
  };

  let review: StepState = 'later';
  if (budgetStop) review = 'needs_input';
  else if (recoveryStop) review = 'stopped';
  else if (paused === 'medical_plans' && interrupt?.message) review = 'needs_input';
  else if (hasFinalReport) review = 'ready';

  const steps: Array<Omit<JourneyStep, 'note'> & { note?: string }> = [
    { id: 'overview', title: 'Planning overview', state: input.hasMessages || hasFinalReport ? 'decided' : 'current',
      note: input.hasMessages || hasFinalReport ? 'Started' : 'Start here' },
    { id: 'requirements', title: 'My travel requirements', state: input.requirementsReady ? 'ready' : 'needs_input',
      note: input.requirementsReady ? 'From your profile' : 'Some details are missing' },
    { id: 'treatment', title: 'Treatment options', state: optionStep('medical_plans') },
    { id: 'review', title: 'Budget & recovery review', state: review,
      note: review === 'ready' ? 'See your plan' : undefined },
    { id: 'travel', title: 'Travel arrangements', state: optionStep('travel_arrangements') },
    { id: 'logistics', title: 'Local logistics', state: optionStep('travel_logistics'),
      note: hasFinalReport && !decided.has('travel_logistics') ? 'Not part of this plan' : undefined },
    { id: 'final', title: 'Final travel plan', state: hasFinalReport ? 'ready' : 'not_started',
      note: hasFinalReport ? 'Ready in this tab' : undefined },
  ];
  return steps.map((s) => ({ ...s, note: s.note ?? STATE_NOTES[s.state] }));
}

export const isDecisionRecord = (content: string) =>
  content.startsWith('I have selected:') || content.startsWith('I have updated my request') || content.includes('🔄');

// Live-region text when a new pause arrives (doc 06 §6).
export function announcementFor(interrupt: InterruptData | null): string {
  if (!interrupt) return '';
  const n = interrupt.output?.length ?? 0;
  if (interrupt.recovery_stop) return 'Planning has stopped at the recovery check.';
  if (n === 0) {
    if (interrupt.planning_type === 'medical_plans') return 'Your budget needs attention before planning can continue.';
    return 'We need a few more details to continue.';
  }
  const what = interrupt.planning_type === 'medical_plans' ? 'Treatment options'
    : interrupt.planning_type === 'travel_arrangements' ? 'Travel options' : 'Local logistics options';
  return `${what} are ready. ${n} option${n === 1 ? '' : 's'}.`;
}
