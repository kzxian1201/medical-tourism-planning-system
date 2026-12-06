// frontend/pages/plan/index.tsx
// Planning Workspace + AI Concierge (docs 05-08). The request, decision payloads, SSE
// handling and session logic are unchanged: everything below is presentation over
// useMedicalAgent and SessionContext. What the composer sends is decided by
// lib/composerRoute.ts (Phase 4: the budget stop no longer sends a logistics redo).
//
// Composition (Phase 4): one desk on a still atmosphere. The journey spine (with the
// choices made) on the left, the current step in the centre as the strongest element,
// the requirements slip folded above it once planning starts, the Concierge on glass
// at the right. Motion follows real state: the stage re-enters when the paused step
// changes; nothing animates to suggest progress the planner has not reported.
import React, { useState, useContext, useEffect, useMemo, useRef, useCallback } from 'react';
import Link from 'next/link';
import { motion } from 'framer-motion';
import { MessageCircle, CircleCheck } from 'lucide-react';
import AgentPlanningPageLayout from '../../components/layouts/AgentPlanningPageLayout';
import FinalizedPlanDisplay from '../../components/displays/FinalizedPlanDisplay';
import PlanSummaryDisplay from '../../components/displays/PlanSummaryDisplay';
import JourneyRail from '../../components/workspace/JourneyRail';
import PlanningBrief, { requirementsReady } from '../../components/workspace/PlanningBrief';
import ConciergePanel from '../../components/workspace/ConciergePanel';
import Button, { buttonClasses } from '../../components/ui/Button';
import { Notice, EmptyState } from '../../components/ui/Notice';
import { Atmosphere, veilClasses } from '../../components/ui/Surface';
import LoadingSpinner from '../../components/ui/LoadingSpinner';
import { SessionContext } from '../../contexts/SessionContext';
import { useMedicalAgent } from '../../hooks/useMedicalAgent';
import { composerRoute, composerPayload } from '../../lib/composerRoute';
import { variants } from '../../motion/system';
import { deriveJourney, announcementFor, type PlanningType } from '../../components/workspace/journey';

const STEP_LABEL: Record<PlanningType, string> = {
  medical_plans: 'Treatment',
  travel_arrangements: 'Travel',
  travel_logistics: 'Local logistics',
};

const HOW_IT_WORKS = [
  'Check your requirements above. If anything is wrong, update it in your profile.',
  "Tell the concierge which treatment you're considering.",
  'Compare the treatment, travel and local options it suggests, and choose.',
  "Review your plan: what's known, what's estimated and what's still missing.",
];

const Dots: React.FC = () => (
  <span aria-hidden="true" className="flex gap-1">
    {[0, 1, 2].map((i) => (
      <span key={i} className="h-1.5 w-1.5 rounded-full bg-gw-rain motion-safe:animate-gw-dot" style={{ animationDelay: `${i * 200}ms` }} />
    ))}
  </span>
);

const PlanPage: React.FC = () => {
  const { sessionState, startNewPlan, planError, userId, authReady, profileData } = useContext(SessionContext) as any;
  const backendUrl = process.env.NEXT_PUBLIC_BACKEND_BASE_URL || 'http://127.0.0.1:8000';

  const {
    messages, sendMessage, isLoading, streamingContent, agentStatus, interruptData,
    needsNewPlan, setNeedsNewPlan, interruptedStep
  } = useMedicalAgent(backendUrl);

  const [inputVal, setInputVal] = useState<string>('');
  const [conciergeOpen, setConciergeOpen] = useState<boolean>(false);
  // Selections made in this tab, by step: presentation only (the payload is unchanged).
  const [decisions, setDecisions] = useState<Array<{ step: PlanningType; name: string }>>([]);
  // The option just chosen, shown while the planner prepares the next step.
  const [lastChoice, setLastChoice] = useState<string | null>(null);
  const decisionRef = useRef<HTMLDivElement>(null);

  const handleDecision = async (decision: any) => {
    if (decision?.type === 'select' && interruptData?.planning_type) {
      const step = interruptData.planning_type;
      const name = decision.display_name || decision.selected_id;
      setDecisions((prev) => [...prev.filter((d) => d.step !== step), { step, name }]);
      setLastChoice(name);
    } else {
      setLastChoice(null);
    }
    await sendMessage(JSON.stringify(decision), sessionState, true);
  };

  const route = composerRoute(interruptData);
  const isBudgetStop = route.kind === 'closed' && route.reason === 'budget';
  const isCityStop = route.kind === 'closed' && route.reason === 'city';

  let dynamicPlaceholder = "Type your medical request...";
  if (route.kind === 'redo') {
    dynamicPlaceholder = route.target_node === 'travel_dept'
      ? "e.g., Flying from Kota Kinabalu, 10 June to 15 June..."
      : "e.g., Wheelchair access, halal food...";
  }

  const handleSubmit = async (e: React.SyntheticEvent) => {
    e.preventDefault();
    if (!inputVal.trim() || isLoading) return;
    const outgoing = composerPayload(route, inputVal);
    if (!outgoing) return;
    setInputVal('');
    setLastChoice(null);
    await sendMessage(outgoing.userInput, sessionState, outgoing.isResume);
  };

  const handleNewPlan = async () => {
    try {
      await startNewPlan();
      setNeedsNewPlan(false);
      setDecisions([]);
      setLastChoice(null);
    } catch {
      // Shown through planError.
    }
  };

  // interruptedStep: a run that stopped inside a step (NF-25) is run again unchanged.
  const isInputDisabled = isLoading || needsNewPlan || !!interruptedStep || !sessionState?.sessionId
    || route.kind === 'closed';

  const disabledReason = !sessionState?.sessionId ? 'Getting your plan ready…'
    : isLoading ? 'Working on it…'
      : needsNewPlan ? "This plan can't be continued. Start a new plan to carry on."
        : interruptedStep ? 'This step stopped partway. Run it again to continue.'
          : isBudgetStop ? 'Correct the budget on your Profile page, then start a new plan to use it.'
            : isCityStop ? 'No clinic was proposed in the city you chose. Start a new plan to try again.'
            : route.kind === 'closed' ? 'Choose one of the options, or regenerate them.' : '';

  // The plan uses the profile copy it was started with; fall back to the saved profile.
  const brief = sessionState?.profileData && Object.keys(sessionState.profileData).length > 0
    ? sessionState.profileData : profileData;
  const decidedSet = useMemo(() => new Set(decisions.map((d) => d.step)), [decisions]);
  const hasFinalReport = !!sessionState?.final_report;
  const steps = deriveJourney({
    hasMessages: messages.length > 0,
    isWorking: isLoading,
    requirementsReady: requirementsReady(brief),
    interrupt: interruptData,
    decided: decidedSet,
    hasFinalReport,
  });
  const announcement = announcementFor(interruptData);

  // A new pause: move focus to it so keyboard and screen-reader users land on the choice.
  useEffect(() => {
    if (interruptData) {
      setConciergeOpen(false);
      setLastChoice(null);
      decisionRef.current?.focus({ preventScroll: true });
    }
  }, [interruptData]);
  // A missing-details pause needs the composer.
  useEffect(() => { if (route.kind === 'redo') setConciergeOpen(true); }, [route.kind]);

  const closeConcierge = useCallback(() => setConciergeOpen(false), []);
  // The conversation lives in this tab's memory only (UX-16), so say so before it starts.
  const reloadNote = !!sessionState?.sessionId && messages.length === 0 && !interruptData && !hasFinalReport;

  if (!authReady) {
    return <div className="flex min-h-[50vh] items-center justify-center"><LoadingSpinner messageType="auth" /></div>;
  }

  if (!userId) {
    return (
      <AgentPlanningPageLayout>
        <EmptyState
          headingLevel="h1"
          title="Log in to start planning"
          action={
            <div className="flex flex-wrap justify-center gap-3">
              <Link href="/login" className={buttonClasses('primary')}>Log in</Link>
              <Link href="/register" className={buttonClasses('secondary')}>Create an account</Link>
            </div>
          }
        >
          Your plan starts from the travel details saved to your account. GoWell MY is for planning only: it
          doesn&apos;t book, diagnose or give medical clearance.
        </EmptyState>
      </AgentPlanningPageLayout>
    );
  }

  if (hasFinalReport) {
    return (
      <div className="relative isolate">
        <Atmosphere />
        <AgentPlanningPageLayout>
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-[220px_minmax(0,1fr)] xl:gap-10">
            <aside className="xl:sticky xl:top-14 xl:self-start"><JourneyRail steps={steps} decisions={decisions} /></aside>
            <div role="status" className="sr-only">Your plan is ready.</div>
            <FinalizedPlanDisplay
              plan={sessionState.final_report}
              onReset={handleNewPlan}
            />
          </div>
        </AgentPlanningPageLayout>
      </div>
    );
  }

  // What the centre of the desk shows now. The key changes only with real state.
  const stageKey = interruptData
    ? `pause-${interruptData.planning_type}-${interruptData.output?.length ?? 0}-${interruptData.recovery_stop ?? ''}`
    : isLoading ? 'working' : messages.length === 0 ? 'intro' : 'idle';

  const nowLine = interruptData ? announcement
    : isLoading ? 'Working on this step…'
      : messages.length === 0 ? "Check your requirements, then tell the concierge what you're considering."
        : "Continue with the concierge when you're ready.";

  return (
    <div className="relative isolate">
      <Atmosphere />
      <AgentPlanningPageLayout>
        <div className="mb-6 lg:mb-8">
          <h1 className="font-display text-display-m font-semibold text-gw-ink sm:text-display-l">Your medical travel plan</h1>
          {/* The live region below announces changes; this line is the visual equivalent. */}
          <p className="mt-1 text-body-s text-gw-ink-soft" aria-hidden="true">{nowLine}</p>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_360px] lg:gap-8 xl:grid-cols-[220px_minmax(0,1fr)_380px]">
          <aside className="lg:col-span-2 xl:sticky xl:top-14 xl:col-span-1 xl:self-start">
            <JourneyRail steps={steps} decisions={decisions} reloadNote={reloadNote} />
          </aside>

          <div className="min-w-0 space-y-6">
            {(needsNewPlan || planError) && (
              <Notice tone="block" role="alert" title={planError || "This plan can't be continued."}
                      action={<Button onClick={handleNewPlan}>{needsNewPlan ? 'Start a new plan' : 'Try again'}</Button>} />
            )}
            {interruptedStep && !isLoading && (
              <Notice tone="incomplete" title="This step stopped before it finished."
                      action={
                        <Button onClick={() => handleDecision({ type: 'redo', target_node: interruptedStep })}>
                          Run this step again
                        </Button>
                      }>
                It will run again with the same details.
              </Notice>
            )}

            {!sessionState?.sessionId && !planError ? (
              <div className="gw-paper px-6 py-6"><LoadingSpinner message="Getting your plan ready…" /></div>
            ) : (
              <PlanningBrief profile={brief} defaultOpen={messages.length === 0} />
            )}

            {decisions.length > 0 && (
              <ul aria-label="Chosen so far" className="flex flex-wrap gap-x-5 gap-y-1.5 xl:hidden">
                {decisions.map((d) => (
                  <li key={d.step} className="flex min-w-0 items-center gap-1.5 text-body-s text-gw-ink">
                    <CircleCheck className="h-4 w-4 shrink-0 text-gw-decision" aria-hidden />
                    <span className="truncate"><span className="text-gw-ink-soft">{STEP_LABEL[d.step]}:</span> <span className="font-semibold">{d.name}</span></span>
                  </li>
                ))}
              </ul>
            )}

            <div role="status" aria-live="polite" className="sr-only">{announcement}</div>

            <div ref={decisionRef} tabIndex={-1} aria-label="Current step" className="scroll-mt-16 focus:outline-none">
              <motion.div key={stageKey} variants={variants.rise} initial="initial" animate="animate">
                {interruptData ? (
                  <>
                    <PlanSummaryDisplay
                      content={{ planning_type: interruptData.planning_type, payload: interruptData }}
                      onSelect={handleDecision}
                    />
                    {isBudgetStop && (
                      <div className="mt-4 flex flex-wrap items-center gap-3">
                        <Button variant="secondary" onClick={handleNewPlan}>Start a new plan</Button>
                        <p className="text-body-s text-gw-ink-soft">Do this once you&apos;ve updated your budget. A new plan starts from your saved profile.</p>
                      </div>
                    )}
                    {isCityStop && (
                      <div className="mt-4 flex flex-wrap items-center gap-3">
                        <Button variant="secondary" onClick={handleNewPlan}>Start a new plan</Button>
                        <p className="text-body-s text-gw-ink-soft">Nothing from this plan is carried over. A new plan starts from your saved profile.</p>
                      </div>
                    )}
                  </>
                ) : isLoading ? (
                  <section aria-busy="true" aria-label="Working on this step" className="space-y-4">
                    {lastChoice && (
                      <p className="flex items-center gap-2 text-body-s text-gw-ink">
                        <CircleCheck className="h-4 w-4 shrink-0 text-gw-decision" aria-hidden />
                        <span><span className="text-gw-ink-soft">You chose</span> <span className="font-semibold">{lastChoice}</span></span>
                      </p>
                    )}
                    <div className="overflow-hidden rounded-surface border border-gw-stone/80 bg-gw-rice shadow-elev-1">
                      {/* The hook's own status text; tool lines are not shown. */}
                      <p className="flex items-center gap-2 border-b border-gw-stone/70 px-5 py-3.5 text-body-s font-semibold text-gw-rain-deep sm:px-7">
                        <Dots />
                        {agentStatus && !agentStatus.startsWith('Using ') ? agentStatus : 'Working on this step…'}
                      </p>
                      <div aria-hidden="true" className="divide-y divide-gw-stone/60">
                        {[0, 1].map((i) => (
                          <div key={i} className="grid grid-cols-1 gap-4 px-5 py-5 sm:px-7 md:grid-cols-[minmax(0,1fr)_13rem]">
                            <div className="space-y-2.5">
                              <div className="gw-shimmer h-4 w-2/3 rounded-full" />
                              <div className="gw-shimmer h-3 w-1/3 rounded-full" />
                              <div className="gw-shimmer h-3 w-11/12 rounded-full" />
                            </div>
                            <div className="gw-shimmer h-11 rounded-control" />
                          </div>
                        ))}
                      </div>
                    </div>
                  </section>
                ) : messages.length === 0 ? (
                  <section aria-labelledby="how-h" className="px-1">
                    <h2 id="how-h" className="font-display text-[26px] font-semibold text-gw-ink">How this works</h2>
                    <ol className="mt-4 grid grid-cols-1 gap-x-8 gap-y-4 sm:grid-cols-2">
                      {HOW_IT_WORKS.map((t, i) => (
                        <li key={t} className="flex gap-3 text-body-s text-gw-ink">
                          <span className="tabular font-display text-[26px] font-semibold leading-none text-gw-rain" aria-hidden="true">{i + 1}</span>
                          <span className="pt-0.5">{t}</span>
                        </li>
                      ))}
                    </ol>
                    <button type="button" onClick={() => setConciergeOpen(true)}
                            aria-controls="concierge" aria-expanded={conciergeOpen}
                            className={buttonClasses('primary', 'md', 'mt-6 lg:hidden')}>
                      Ask the concierge
                    </button>
                  </section>
                ) : null}
              </motion.div>
            </div>
          </div>

          <ConciergePanel
            messages={messages}
            streamingContent={streamingContent}
            isLoading={isLoading}
            agentStatus={agentStatus}
            inputVal={inputVal}
            setInputVal={setInputVal}
            onSubmit={handleSubmit}
            placeholder={dynamicPlaceholder}
            inputDisabled={isInputDisabled}
            disabledReason={disabledReason}
            showWelcome={messages.length === 0 && !isLoading && !interruptData}
            awaitingDecision={route.kind === 'closed' && route.reason === 'choose'}
            open={conciergeOpen}
            onClose={closeConcierge}
          />
        </div>

        {/* Floating opener below 1024px; the panel is docked above that. It stays mounted
            so focus can return to it when the concierge closes. */}
        <button
          type="button"
          onClick={() => setConciergeOpen(true)}
          aria-controls="concierge"
          aria-expanded={conciergeOpen}
          data-veil="float"
          data-concierge-opener
          data-print-hide
          tabIndex={conciergeOpen ? -1 : 0}
          aria-hidden={conciergeOpen || undefined}
          className={veilClasses('float', `fixed bottom-5 right-5 z-[65] flex min-h-[56px] items-center gap-2 px-5 font-semibold text-gw-ink
            transition-[transform,opacity] duration-gentle ease-settle hover:-translate-y-0.5 lg:hidden
            ${conciergeOpen ? 'pointer-events-none translate-y-4 opacity-0' : ''}`)}
        >
          <MessageCircle className="h-5 w-5 text-gw-rain" aria-hidden />
          Ask the concierge
          {route.kind === 'redo' && <span className="ml-1 rounded-full bg-gw-incomplete-bg px-2 py-0.5 text-caption text-gw-incomplete-fg">Needs your input</span>}
        </button>
      </AgentPlanningPageLayout>
    </div>
  );
};

export default PlanPage;
