// frontend/motion/system.ts
// GoWell MY motion system (Phase 4). One small vocabulary, shared by framer-motion
// (this file) and CSS (the --motion-* custom properties in styles/globals.css, and the
// duration / easing keys in tailwind.config.js). Keep the three in step.
//
// Principles
// - Motion answers something: a user action, or a real state change from the planner.
//   Nothing loops for decoration; nothing simulates agent progress.
// - Content is never held back: entrances start visible enough to read and finish fast.
// - Under prefers-reduced-motion, MotionConfig reducedMotion="user" drops transforms
//   (opacity still fades), and the CSS layer collapses durations to ~0.

/** Seconds. Mirrors --motion-* in globals.css. */
export const DURATION = {
  instant: 0.1, // press feedback, colour flips
  quick: 0.16,  // hover, focus, small state changes
  base: 0.24,   // entrances of content blocks, dialogs
  gentle: 0.32, // sheets, drawers, the concierge
  page: 0.42,   // route entrances (opacity only)
} as const;

/** Cubic-bezier control points. Mirrors the transitionTimingFunction keys in tailwind.config.js. */
export const EASE = {
  standard: [0.25, 0.1, 0.25, 1],  // state changes
  enter: [0.2, 0.9, 0.2, 1],       // things arriving: fast out, soft landing
  settle: [0.32, 0.72, 0, 1],      // sheets and drawers: a heavy, damped glide
  exit: [0.4, 0, 1, 1],            // things leaving: quick, out of the way
} as const;

/** A damped spring with no visible overshoot, for indicators that move between places. */
export const SPRING_SETTLE = { type: 'spring', stiffness: 420, damping: 40, mass: 0.9 } as const;

/** Stagger between siblings, seconds. Kept short so a list of 6 is in place in < 0.4 s. */
export const STAGGER = 0.045;

export const transition = {
  enter: { duration: DURATION.base, ease: EASE.enter },
  exit: { duration: DURATION.quick, ease: EASE.exit },
  sheet: { duration: DURATION.gentle, ease: EASE.settle },
  // Route entrances fade over `base`, not `page`: content must be readable at once.
  page: { duration: DURATION.base, ease: EASE.standard },
} as const;

/** Variants used across the product. Distances are small (<= 8px): calm, not showy. */
export const variants = {
  /** A block of content arriving in place. */
  rise: {
    initial: { opacity: 0, y: 8 },
    animate: { opacity: 1, y: 0, transition: transition.enter },
    exit: { opacity: 0, y: -4, transition: transition.exit },
  },
  /** Parent of a staggered group; children use `rise`. */
  group: {
    initial: {},
    animate: { transition: { staggerChildren: STAGGER } },
  },
  /** Route entrance: opacity only, so nothing shifts under the reader. */
  page: {
    initial: { opacity: 0 },
    animate: { opacity: 1, transition: transition.page },
  },
  /** Dialogs: a short lift into focus. */
  dialog: {
    initial: { opacity: 0, y: 10, scale: 0.985 },
    animate: { opacity: 1, y: 0, scale: 1, transition: transition.enter },
    exit: { opacity: 0, y: 4, scale: 0.99, transition: transition.exit },
  },
  scrim: {
    initial: { opacity: 0 },
    animate: { opacity: 1, transition: { duration: DURATION.quick } },
    exit: { opacity: 0, transition: { duration: DURATION.quick } },
  },
} as const;
