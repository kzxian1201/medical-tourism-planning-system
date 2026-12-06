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

// The hero illustration shows three of the real steps, numbered as in STEPS.
const HERO_STEPS = [2, 3, 4].map((i) => [String(i + 1).padStart(2, '0'), STEPS[i][0], STEPS[i][2]] as const);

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

// Step markers use one colour family (owner review, 2026-12-06: the mix of teal and sage markers
// read as incoherent). A step where the planner waits is a solid deep-sage disc with white
// numerals (5.5:1); other steps are an outlined sage ring. Every pausing step also says so in text.
const NODE_PAUSE = 'border-gw-decision bg-gw-decision text-white';
const NODE_PLAIN = 'border-gw-decision/45 bg-gw-rice text-gw-decision';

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

        {/* Hero visual (final polish, 2026-12-06). The earlier arch held only a blank shape, so it
            said nothing about the product. It now shows, as a labelled illustration, the real
            steps where the planner waits for the traveller (taken from STEPS, the same workflow
            wording used below). No photograph, facility, person, price or provider is shown.
            Decorative duplicate of content on the page, so it is hidden from assistive tech. */}
        <div className="lg:col-span-5 motion-safe:animate-gw-fade" aria-hidden="true">
          <div className="relative isolate mx-auto flex w-full max-w-[420px] flex-col justify-end gap-4 overflow-hidden rounded-t-[999px] bg-gradient-to-b from-gw-misty/60 via-gw-mist to-gw-sagemist px-[8%] pb-5 pt-[30%] shadow-[inset_0_1px_0_rgb(255_255_255/0.6)] sm:min-h-[500px] sm:pb-6">
            <BambooMotif className="absolute -right-10 top-0 -z-10 h-full w-[80%] opacity-70" />
            <div>
              <div className="gw-paper flex flex-col gap-3 px-4 py-4 sm:gap-4 sm:px-5 sm:py-5">
                <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-gw-muted">Illustration · planning steps</p>
                {HERO_STEPS.map(([n, title, pause]) => (
                  <div key={n} className="flex items-center gap-3">
                    <span className={`tabular flex h-8 w-8 shrink-0 items-center justify-center rounded-full border font-display text-[16px] font-semibold
                      ${pause ? NODE_PAUSE : NODE_PLAIN}`}>
                      {n}
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate text-body-s font-semibold text-gw-ink">{title}</span>
                      {pause && <span className="block text-caption text-gw-decision">{pause}</span>}
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <Veil variant="popover" className="flex items-center gap-3 px-4 py-3">
              <span className="h-2 w-2 shrink-0 rounded-full bg-gw-aqua shadow-[0_0_0_4px_rgb(117_207_201/0.25)]" />
              <span>
                <span className="block text-body-s font-semibold text-gw-ink">You choose at every step</span>
                <span className="block text-caption text-gw-ink-soft">Nothing is chosen for you.</span>
              </span>
            </Veil>
          </div>
        </div>
      </section>

      {/* Journey (final polish, 2026-12-06): two columns on wide screens. The heading, a short
          explanation and a key for the markers stay in view on the left while the seven steps run
          down one spine on the right, read top to bottom. The earlier alternating timeline made
          the eye zig-zag between title and description. Below lg it is one column, in the same
          order. Step wording is unchanged. */}
      <section aria-labelledby="journey-h" className="border-y border-gw-stone/70 bg-gw-rice">
        <div className="mx-auto grid max-w-[1120px] grid-cols-1 gap-12 px-4 py-20 sm:px-6 lg:grid-cols-12 lg:gap-16 lg:px-8 lg:py-28">
          <header data-reveal className="lg:col-span-5">
            <div className="lg:sticky lg:top-[calc(var(--gw-top-stack)+32px)]">
              <h2 id="journey-h" style={at(0)} className={SECTION_H}>How planning works</h2>
              <p style={at(1)} className={SECTION_LEAD}>
                Seven steps. Whenever there&apos;s a decision to make, the planner waits for you.
              </p>
              {/* Visual key only: every pausing step also says so in text, so it is hidden from assistive tech. */}
              <ul aria-hidden="true" style={at(2)} className="gw-reveal mt-8 space-y-3 border-t border-gw-stone/80 pt-6 text-body-s">
                <li className="flex items-center gap-3">
                  <span aria-hidden="true" className={`h-4 w-4 shrink-0 rounded-full border ${NODE_PAUSE}`} />
                  <span className="text-gw-ink">A step where the planner waits, or may pause, for your decision.</span>
                </li>
                <li className="flex items-center gap-3">
                  <span aria-hidden="true" className={`h-4 w-4 shrink-0 rounded-full border ${NODE_PLAIN}`} />
                  <span className="text-gw-ink-soft">A step that prepares information for you to read.</span>
                </li>
              </ul>
            </div>
          </header>

          <ol className="lg:col-span-7">
            {STEPS.map(([title, body, pause], i) => {
              const last = i === STEPS.length - 1;
              return (
                <li key={title} data-reveal
                    className="relative grid grid-cols-[48px_minmax(0,1fr)] gap-x-5 pb-10 last:pb-0 lg:gap-x-7 lg:pb-12">
                  {/* Spine segment down to the next step's marker */}
                  {!last && (
                    <span aria-hidden="true"
                          className="gw-spine-seg absolute bottom-0 left-[23.5px] top-[48px] w-px bg-gradient-to-b from-gw-decision/45 to-gw-stone" />
                  )}
                  <div className="col-start-1 row-span-2 row-start-1 flex justify-center">
                    <span aria-hidden="true"
                          className={`gw-node tabular relative z-10 flex h-12 w-12 items-center justify-center rounded-full border font-display text-[22px] font-semibold
                            ${pause ? NODE_PAUSE : NODE_PLAIN}`}>
                      {String(i + 1).padStart(2, '0')}
                    </span>
                  </div>

                  <div style={at(0)} className="gw-reveal col-start-2 row-start-1 min-w-0 pt-1.5">
                    <h3 className="font-display text-display-step font-semibold text-gw-ink text-balance">
                      <span className="sr-only">Step {i + 1}: </span>{title}
                    </h3>
                    {pause && (
                      <p className="mt-1.5 flex items-center gap-2 text-caption font-semibold text-gw-decision">
                        <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-gw-decision" />
                        {pause}
                      </p>
                    )}
                  </div>

                  <p style={at(1)} className="gw-reveal col-start-2 row-start-2 mt-2 min-w-0 max-w-[52ch] text-body text-gw-ink-soft text-pretty">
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
