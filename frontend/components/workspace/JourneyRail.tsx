// frontend/components/workspace/JourneyRail.tsx
// The journey spine (>=1280px) or a progress strip (<1280px). The word "Stage" is not used.
// Phase 4: the decision log lives here. A step chosen in this tab shows the chosen option
// under it, so "what I decided" and "where I am" are one object instead of two cards.
// Motion is tied to real state only: the current-step plate glides when the paused step
// changes, and a step's marker rings once when a choice is recorded for it.
import React from 'react';
import { motion } from 'framer-motion';
import { Check, CircleAlert, OctagonX } from 'lucide-react';
import type { JourneyStep, StepState, PlanningType } from './journey';
import { SPRING_SETTLE } from '../../motion/system';

const DOT: Record<StepState, string> = {
  not_started: 'border-gw-control/70 bg-gw-canvas text-gw-ink-soft',
  current: 'border-gw-rain bg-gw-rain text-white',
  working: 'border-gw-rain bg-gw-mist text-gw-rain',
  decided: 'border-gw-decision bg-gw-decision text-white motion-safe:animate-gw-settle',
  needs_input: 'border-gw-incomplete-fg bg-gw-incomplete-bg text-gw-incomplete-fg',
  stopped: 'border-gw-block-fg bg-gw-block-bg text-gw-block-fg',
  ready: 'border-gw-decision bg-gw-sagemist text-gw-decision',
  later: 'border-gw-stone bg-gw-rice text-gw-ink-soft',
};

const SEGMENT: Record<StepState, string> = {
  not_started: 'bg-gw-stone/80',
  current: 'bg-gw-rain',
  working: 'gw-shimmer bg-gw-mist',
  decided: 'bg-gw-decision',
  needs_input: 'bg-gw-incomplete-fg',
  stopped: 'bg-gw-block-fg',
  ready: 'bg-gw-decision/70',
  later: 'bg-gw-stone/60',
};

const STEP_FOR: Record<PlanningType, JourneyStep['id']> = {
  medical_plans: 'treatment',
  travel_arrangements: 'travel',
  travel_logistics: 'logistics',
};

const WorkingMark: React.FC = () => (
  <span aria-hidden="true" className="flex gap-[3px]">
    {[0, 1, 2].map((i) => (
      <span key={i} className="h-1 w-1 rounded-full bg-current motion-safe:animate-gw-dot" style={{ animationDelay: `${i * 180}ms` }} />
    ))}
  </span>
);

const Marker: React.FC<{ step: JourneyStep; index: number; size?: 'sm' | 'md' }> = ({ step, index, size = 'md' }) => {
  const icon = step.state === 'decided' || step.state === 'ready' ? <Check className="h-3.5 w-3.5" aria-hidden />
    : step.state === 'needs_input' ? <CircleAlert className="h-3.5 w-3.5" aria-hidden />
      : step.state === 'stopped' ? <OctagonX className="h-3.5 w-3.5" aria-hidden />
        : step.state === 'working' ? <WorkingMark />
          : <span className="tabular text-caption font-semibold">{index + 1}</span>;
  return (
    <span className={`relative z-[1] flex shrink-0 items-center justify-center rounded-full border-2 transition-[background-color,border-color,color] duration-base ease-standard
      ${size === 'sm' ? 'h-6 w-6' : 'h-7 w-7'} ${DOT[step.state]}`}>
      {icon}
    </span>
  );
};

export interface JourneyRailProps {
  steps: JourneyStep[];
  /** Options chosen in this tab, by step. Shown under the step they belong to. */
  decisions?: Array<{ step: PlanningType; name: string }>;
  reloadNote?: boolean;
}

const JourneyRail: React.FC<JourneyRailProps> = ({ steps, decisions = [], reloadNote }) => {
  // The active step; with none (the plan is finished), the furthest step that is ready.
  const active = steps.findIndex((s) => s.state === 'current' || s.state === 'working' || s.state === 'needs_input' || s.state === 'stopped');
  const lastReady = steps.map((s) => s.state === 'ready' || s.state === 'decided').lastIndexOf(true);
  const currentIndex = active >= 0 ? active : Math.max(0, lastReady);
  const current = steps[currentIndex];
  const choiceFor = new Map(decisions.map((d) => [STEP_FOR[d.step], d.name]));

  return (
    <nav aria-label="Planning steps" data-print-hide>
      {/* Progress strip below 1280px */}
      <details className="gw-disclosure group xl:hidden">
        <summary className="flex min-h-[44px] cursor-pointer items-center gap-4 rounded-control py-1">
          <span className="min-w-0 flex-1">
            <span className="flex items-baseline justify-between gap-3">
              <span className="truncate text-body-s">
                <span className="text-gw-ink-soft">Step {currentIndex + 1} of {steps.length}: </span>
                <span className="font-semibold text-gw-ink">{current.title}</span>
              </span>
              <span className="shrink-0 text-body-s font-semibold text-gw-rain">
                <span className="group-open:hidden">All steps</span>
                <span className="hidden group-open:inline">Hide steps</span>
              </span>
            </span>
            <span className="mt-2 grid grid-cols-7 gap-1" aria-hidden="true">
              {steps.map((s) => (
                <span key={s.id} className={`h-1 rounded-full transition-colors duration-base ease-standard ${SEGMENT[s.state]}`} />
              ))}
            </span>
          </span>
        </summary>
        <ol className="mt-3 grid grid-cols-1 gap-x-6 gap-y-2.5 pb-1 sm:grid-cols-2">
          {steps.map((step, i) => (
            <li key={step.id} className="flex items-start gap-3" aria-current={i === currentIndex ? 'step' : undefined}>
              <Marker step={step} index={i} size="sm" />
              <span className="min-w-0 text-body-s">
                <span className="font-semibold text-gw-ink">{step.title}</span>{' '}
                <span className="text-gw-ink-soft">({step.note})</span>
                {choiceFor.get(step.id) && <span className="block truncate text-gw-decision">{choiceFor.get(step.id)}</span>}
              </span>
            </li>
          ))}
        </ol>
      </details>

      {/* Spine at 1280px and above */}
      <div className="hidden xl:block">
        <p className="mb-3 pl-2 text-body-s font-semibold text-gw-ink-soft">Your journey</p>
        <ol className="relative">
          <span aria-hidden="true" className="absolute bottom-6 left-[21px] top-6 w-px bg-gradient-to-b from-gw-stone via-gw-stone to-transparent" />
          {steps.map((step, i) => {
            const isCurrent = i === currentIndex;
            const choice = choiceFor.get(step.id);
            return (
              <li key={step.id} aria-current={isCurrent ? 'step' : undefined} className="relative flex gap-3 px-2 py-2.5">
                {isCurrent && (
                  <motion.span
                    layoutId="journey-current"
                    transition={SPRING_SETTLE}
                    aria-hidden="true"
                    className="absolute inset-0 rounded-control bg-gw-rice shadow-elev-1 ring-1 ring-gw-stone/70"
                  />
                )}
                <Marker step={step} index={i} />
                <div className="relative min-w-0">
                  <p className={`text-body-s font-semibold transition-colors duration-base ${isCurrent ? 'text-gw-ink' : 'text-gw-ink-soft'}`}>{step.title}</p>
                  <p className="text-caption text-gw-ink-soft">{step.note}</p>
                  {choice && (
                    <p key={choice} className="mt-1 border-l-2 border-gw-decision pl-2 text-caption font-semibold text-gw-ink motion-safe:animate-gw-rise">
                      {choice}
                    </p>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
        {decisions.length > 0 && (
          <p className="mt-3 pl-2 text-caption text-gw-ink-soft">Choices are kept only in this browser tab.</p>
        )}
      </div>
      {reloadNote && (
        <p className="mt-3 pl-2 text-caption text-gw-ink-soft">Earlier steps of a session aren&apos;t shown again after a reload.</p>
      )}
    </nav>
  );
};

export default JourneyRail;
