// frontend/pages/index.tsx
// Landing (Layer C, Editorial Canvas). Copy follows WS-07 (L-1..L-10): no live-network,
// accuracy, verification or safety claims the system cannot support.
// Phase 4: one orchestrated moment, the hero arriving in sequence (CSS, so it runs
// before hydration and is skipped under reduced motion).
// Phase 5: the sections below the hero reveal as they scroll into view (motion/useReveal:
// one observer, CSS motion, visible by default); the journey is an alternating timeline on
// a spine that draws step by step; capabilities and limits are a two-part composition.
// Step wording and capability wording are unchanged from Phase 4.1.
import React, { useContext, useRef } from 'react';
import Link from 'next/link';
import { ClipboardList, Scale, Hand, Tag, CalendarRange, Minus, Info } from 'lucide-react';
import { SessionContext } from '../contexts/SessionContext';
import { buttonClasses } from '../components/ui/Button';
import { DocumentSheet, Veil } from '../components/ui/Surface';
import StatusBadge from '../components/ui/StatusBadge';
import ProvenanceChip from '../components/ui/ProvenanceChip';
import BambooMotif from '../components/ui/BambooMotif';
import { AMOUNT_LABELS, RECOVERY_STATUS_LABELS, RECOVERY_NOT_PASSED_NOTE, SOURCE_LABELS } from '../lib/planView';
import { useReveal } from '../motion/useReveal';

const at = (i: number) => ({ '--i': i } as React.CSSProperties);

// [title, description, where the planner waits for the traveller (from the real workflow)]
const STEPS: ReadonlyArray<readonly [string, string, string | null]> = [
  ['Planning overview', 'What the planner can help with, and where it stops.', null],
  ['Your requirements', 'Your starting city, dates, budget and needs, taken from your profile.', null],
  ['Treatment options', 'Compare suggested hospitals and treatments, each labelled with where its details came from.', 'Waits for your choice'],
  ['Budget and recovery review', 'If the first suggested treatment is more than 20% over your budget, planning pauses so you can decide. Your trip dates are also compared with a recovery period.', 'May pause for your review'],
  ['Travel arrangements', 'Suggested travel and a place to stay near the hospital.', 'Waits for your choice'],
  ['Local logistics', 'Local transport and food options, chosen with your dietary or accessibility needs in mind.', 'Waits for your choice'],
  ['Your travel plan', "One document showing what's known, what's estimated and what still needs confirming.", null],
];

const DOES = [
  { Icon: ClipboardList, text: 'Keeps your requirements in one place before planning starts.' },
  { Icon: Scale, text: 'Suggests treatment, travel and local options for you to compare.' },
  { Icon: Hand, text: 'Waits for you at every choice. You can pick an option, ask for new ones or stop.' },
  { Icon: Tag, text: 'Shows where every name and amount comes from.' },
  { Icon: CalendarRange, text: "Checks your trip dates against a recovery period, but only when there's a treatment date and a reviewed recovery record." },
] as const;

const DOES_NOT = [
  'Book, reserve or take payment.',
  "Diagnose, give medical advice or confirm you're fit to fly.",
  'Quote prices. Amounts are estimates only.',
  'Show live flight or hotel availability.',
  'Save a finished plan to your account. It stays in this browser tab.',
];

const SECTION_H = 'gw-reveal font-display text-display-section font-semibold text-gw-ink text-balance';
const SECTION_LEAD = 'gw-reveal mt-4 max-w-[58ch] text-lead text-gw-ink-soft text-pretty';

const Home: React.FC = () => {
  const { userId, authReady } = useContext(SessionContext) as any;
  const isAuthenticated = authReady && userId;
  const pageRef = useRef<HTMLDivElement>(null);
  useReveal(pageRef);

  return (
    <div ref={pageRef} className="w-full">
      {/* Hero */}
      <section className="relative isolate mx-auto grid max-w-[1120px] grid-cols-1 items-center gap-10 px-4 pb-16 pt-12 sm:px-6 lg:grid-cols-12 lg:gap-12 lg:px-8 lg:pb-24 lg:pt-20">
        <div className="gw-stagger [--stagger:70ms] lg:col-span-7">
          <h1 style={at(0)} className="font-display text-display-xl font-medium text-gw-ink text-balance">
            Plan a healthcare trip in or to Malaysia that you can explain to your doctor.
          </h1>
          <p style={at(1)} className="mt-6 max-w-[56ch] text-lead text-gw-ink-soft text-pretty">
            Tell us the healthcare service you&apos;ve chosen. We&apos;ll suggest hospitals, travel and places to stay for you to compare, then
            bring it all into one plan you can go through with your doctor and the hospital. Every choice is yours.
          </p>
          <div style={at(2)} className="mt-8 flex flex-wrap items-center gap-4">
            <Link href={isAuthenticated ? '/plan' : '/register'} className={buttonClasses('primary', 'lg')}>
              {isAuthenticated ? 'Start planning' : 'Create an account'}
            </Link>
            {isAuthenticated ? (
              <Link href="/profile" className={buttonClasses('quiet', 'lg')}>Check your travel profile</Link>
            ) : (
              <Link href="/login" className={buttonClasses('quiet', 'lg')}>Log in</Link>
            )}
          </div>
          <p style={at(3)} className="mt-6 max-w-[62ch] text-caption leading-[1.6] text-gw-ink-soft">
            GoWell MY doesn&apos;t book, take payment, diagnose or give medical clearance. Prices are estimates, not
            quotes. In demo mode, every hospital, price and travel option is synthetic.
          </p>
        </div>

        {/* Arch-masked scene: decorative, drawn locally (no unlicensed imagery) */}
        <div className="lg:col-span-5 motion-safe:animate-gw-fade" aria-hidden="true">
          <div className="relative mx-auto aspect-[4/5] w-full max-w-[420px] overflow-hidden rounded-t-[999px] bg-gradient-to-b from-gw-misty/70 via-gw-mist to-gw-sagemist shadow-[inset_0_1px_0_rgb(255_255_255/0.6)]">
            <div className="absolute inset-x-0 bottom-0 h-1/3 bg-gradient-to-t from-gw-sagemist to-transparent" />
            <div className="absolute bottom-[18%] left-[12%] h-[38%] w-[76%] rounded-t-[999px] border border-white/60 bg-gw-paper/70" />
            <BambooMotif className="absolute -right-8 top-0 h-full w-[90%] opacity-90" />
            <Veil variant="popover" className="absolute bottom-6 left-6 right-6 px-4 py-3.5">
              <p className="text-body-s font-semibold text-gw-ink">You choose at every step</p>
              <p className="text-caption text-gw-ink-soft">Nothing is chosen for you.</p>
            </Veil>
          </div>
        </div>
      </section>

      {/* Journey: an alternating timeline on a spine (one column with the spine on the left below lg) */}
      <section aria-labelledby="journey-h" className="border-y border-gw-stone/70 bg-gw-rice">
        <div className="mx-auto max-w-[1120px] px-4 py-20 sm:px-6 lg:px-8 lg:py-28">
          <header data-reveal className="lg:mx-auto lg:max-w-[46rem] lg:text-center">
            <h2 id="journey-h" style={at(0)} className={SECTION_H}>How planning works</h2>
            <p style={at(1)} className={`${SECTION_LEAD} lg:mx-auto`}>
              Seven steps. Whenever there&apos;s a decision to make, the planner waits for you.
            </p>
          </header>

          <ol className="mt-14 lg:mt-20">
            {STEPS.map(([title, body, pause], i) => {
              const titleLeft = i % 2 === 0;
              const last = i === STEPS.length - 1;
              return (
                <li key={title} data-reveal
                    className="relative grid grid-cols-[48px_minmax(0,1fr)] gap-x-5 pb-12 last:pb-0 lg:grid-cols-[minmax(0,1fr)_96px_minmax(0,1fr)] lg:gap-x-0 lg:pb-16">
                  {/* Spine segment down to the next step's marker */}
                  {!last && (
                    <span aria-hidden="true"
                          className="gw-spine-seg absolute bottom-[-24px] left-[23.5px] top-[48px] w-px bg-gradient-to-b from-gw-rain/45 to-gw-stone lg:left-1/2 lg:-translate-x-1/2" />
                  )}
                  <div className="col-start-1 row-start-1 flex justify-center lg:col-start-2">
                    <span aria-hidden="true"
                          className={`gw-node tabular relative z-10 flex h-12 w-12 items-center justify-center rounded-full border font-display text-[22px] font-semibold
                            ${pause ? 'border-gw-decision/60 bg-gw-sagemist/40 text-gw-decision' : 'border-gw-rain/40 bg-gw-rice text-gw-rain'}`}>
                      {String(i + 1).padStart(2, '0')}
                    </span>
                  </div>

                  <div style={at(0)}
                       className={`gw-reveal col-start-2 row-start-1 min-w-0 pt-1.5 lg:row-start-1 lg:pt-1
                         ${titleLeft ? 'lg:col-start-1 lg:pr-12 lg:text-right' : 'lg:col-start-3 lg:pl-12'}`}>
                    <h3 className="font-display text-display-step font-semibold text-gw-ink text-balance">
                      <span className="sr-only">Step {i + 1}: </span>{title}
                    </h3>
                    {pause && (
                      <p className={`mt-1.5 flex items-center gap-2 text-caption font-semibold text-gw-decision ${titleLeft ? 'lg:justify-end' : ''}`}>
                        <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-gw-decision" />
                        {pause}
                      </p>
                    )}
                  </div>

                  <p style={at(1)}
                     className={`gw-reveal col-start-2 row-start-2 mt-2 min-w-0 max-w-[46ch] text-body text-gw-ink-soft text-pretty lg:row-start-1 lg:mt-0 lg:pt-2.5
                       ${titleLeft ? 'lg:col-start-3 lg:pl-12' : 'lg:col-start-1 lg:justify-self-end lg:pr-12 lg:text-right'}`}>
                    {body}
                  </p>
                </li>
              );
            })}
          </ol>
        </div>
      </section>

      {/* Synthetic example plan (OD-P2-15) */}
      <section aria-labelledby="example-h" className="mx-auto max-w-[1120px] px-4 py-20 sm:px-6 lg:px-8 lg:py-28">
        <div data-reveal className="grid grid-cols-1 gap-10 lg:grid-cols-12 lg:items-start">
          <div className="lg:col-span-5">
            <h2 id="example-h" style={at(0)} className={SECTION_H}>A plan that says what it doesn&apos;t know</h2>
            <p style={at(1)} className={SECTION_LEAD}>
              Each plan keeps what&apos;s known, what&apos;s estimated and what&apos;s still missing apart. Unknown costs
              are never counted as zero, and a recovery period that hasn&apos;t been checked is never shown as passed.
            </p>
          </div>
          <DocumentSheet style={at(2)} className="gw-reveal p-6 sm:p-8 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gw-stone pb-4">
              <p className="font-display text-display-m font-semibold text-gw-ink">Example plan</p>
              <ProvenanceChip kind="synthetic">{SOURCE_LABELS.synthetic}</ProvenanceChip>
            </div>
            <div className="mt-5 space-y-5">
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-h3 font-semibold text-gw-ink">Trip-date recovery check</p>
                  <StatusBadge tone="incomplete">{RECOVERY_STATUS_LABELS.incomplete}</StatusBadge>
                </div>
                <p className="mt-2 text-body-s font-semibold text-gw-incomplete-fg">{RECOVERY_NOT_PASSED_NOTE}</p>
                <p className="mt-1 text-body-s text-gw-ink-soft">Missing information: treatment date.</p>
              </div>
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-h3 font-semibold text-gw-ink">Budget estimate</p>
                  <StatusBadge tone="incomplete">Incomplete estimate</StatusBadge>
                </div>
                <dl className="mt-3 space-y-2 text-body-s">
                  <div className="flex justify-between gap-4 border-b border-gw-stone/70 pb-2">
                    <dt className="text-gw-ink">Treatment (example)</dt>
                    <dd className="tabular text-right font-semibold text-gw-ink">USD 3,000<span className="block font-normal text-gw-ink-soft">{AMOUNT_LABELS.synthetic}</span></dd>
                  </div>
                  <div className="flex justify-between gap-4">
                    <dt className="text-gw-ink">Return flight</dt>
                    <dd className="text-right text-gw-ink-soft">Not known yet</dd>
                  </div>
                </dl>
              </div>
            </div>
          </DocumentSheet>
        </div>
      </section>

      {/* Does / doesn't: what it helps with, and where it stops */}
      <section aria-labelledby="limits-h" className="border-t border-gw-stone/70 bg-gw-rice">
        <div className="mx-auto max-w-[1120px] px-4 py-20 sm:px-6 lg:px-8 lg:py-28">
          <header data-reveal className="max-w-[46rem]">
            <h2 id="limits-h" style={at(0)} className={SECTION_H}>What GoWell MY does, and doesn&apos;t</h2>
            <p style={at(1)} className={SECTION_LEAD}>
              It helps you prepare and compare. Medical and booking decisions stay with you, your doctor and the hospital.
            </p>
          </header>

          <div className="mt-12 grid grid-cols-1 gap-12 lg:mt-16 lg:grid-cols-2 lg:gap-0">
            <div data-reveal className="lg:pr-14">
              <h3 style={at(0)} className="gw-reveal flex items-center gap-3 border-t-2 border-gw-decision pt-4 text-h2 font-semibold text-gw-ink">
                What it helps with
              </h3>
              <ul className="mt-6 space-y-5">
                {DOES.map(({ Icon, text }, i) => (
                  <li key={text} style={at(i + 1)} className="gw-reveal grid grid-cols-[40px_minmax(0,1fr)] items-start gap-4">
                    <span aria-hidden="true" className="flex h-10 w-10 items-center justify-center rounded-[10px] bg-gw-sagemist/45 text-gw-decision">
                      <Icon className="h-5 w-5" strokeWidth={1.7} />
                    </span>
                    <p className="pt-2 text-body text-gw-ink text-pretty">{text}</p>
                  </li>
                ))}
              </ul>
            </div>

            <div data-reveal className="lg:border-l lg:border-gw-stone/80 lg:pl-14">
              <h3 style={at(0)} className="gw-reveal flex items-center gap-3 border-t-2 border-gw-stone pt-4 text-h2 font-semibold text-gw-ink">
                Where it stops
              </h3>
              <ul className="mt-6 space-y-5">
                {DOES_NOT.map((text, i) => (
                  <li key={text} style={at(i + 1)} className="gw-reveal grid grid-cols-[40px_minmax(0,1fr)] items-start gap-4">
                    <span aria-hidden="true" className="flex h-10 w-10 items-center justify-center rounded-full border border-gw-stone text-gw-ink-soft">
                      <Minus className="h-4 w-4" strokeWidth={1.8} />
                    </span>
                    <p className="pt-2 text-body text-gw-ink-soft text-pretty">
                      <span className="sr-only">It doesn&apos;t </span>{text}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <p data-reveal className="gw-reveal mt-14 flex max-w-[72ch] gap-3 border-t border-gw-stone/70 pt-6 text-body-s text-gw-ink-soft">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-gw-rain" aria-hidden />
            <span>
              Before your plan is finished, an AI review compares your chosen flight and hotel with your starting city,
              dates, budget and accessibility needs. It&apos;s an automated judgement, not a safety verification.
            </span>
          </p>
        </div>
      </section>
    </div>
  );
};

export default Home;
