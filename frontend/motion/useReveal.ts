// frontend/motion/useReveal.ts
// Scroll-triggered reveal for the homepage (Phase 5), with no new dependency and no
// re-renders: one IntersectionObserver per page writes a data attribute; CSS does the motion
// (styles/globals.css, "Scroll reveal").
//
// Safety:
// - Markup is visible by default. Nothing is hidden on the server, without JS, without
//   IntersectionObserver, under prefers-reduced-motion, or in print.
// - A block already on screen when the page mounts is never hidden (no flicker), so only
//   blocks that start below the fold are marked "pending".
// - Each block is revealed once and then unobserved; the observer is disconnected on unmount.
import { useEffect, type RefObject } from 'react';

const REDUCE = '(prefers-reduced-motion: reduce)';

export function useReveal(rootRef: RefObject<HTMLElement | null>): void {
  useEffect(() => {
    const root = rootRef.current;
    if (!root || typeof window === 'undefined' || typeof IntersectionObserver === 'undefined') return;
    if (window.matchMedia(REDUCE).matches) return;

    const io = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.setAttribute('data-reveal', 'shown');
        io.unobserve(entry.target);
      }
    }, { rootMargin: '0px 0px -10% 0px', threshold: 0 });

    const fold = window.innerHeight * 0.9;
    root.querySelectorAll<HTMLElement>('[data-reveal]').forEach((block) => {
      if (block.getBoundingClientRect().top < fold) return; // on screen now: leave it as it is
      block.setAttribute('data-reveal', 'pending');
      io.observe(block);
    });

    return () => {
      io.disconnect();
      // Never leave anything hidden behind if the page unmounts mid-scroll.
      root.querySelectorAll('[data-reveal="pending"]').forEach((b) => b.setAttribute('data-reveal', 'shown'));
    };
  }, [rootRef]);
}
