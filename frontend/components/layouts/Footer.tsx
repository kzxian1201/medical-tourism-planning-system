// frontend/components/layouts/Footer.tsx
// Phase 5: a compact closing band on the canvas instead of a heavy dark block. Only content
// that already existed: the wordmark, the "planning only" line used on the sign-in pages,
// the two legal links and the copyright (pinned: "GoWell MY. All rights reserved.").
// Wherever the floating Concierge opener is shown (below 1024px), the footer leaves room for
// it instead of letting it cover the links (Phase 4 minor issue): styles/globals.css,
// html:has([data-concierge-opener]) [data-gw-footer].
import React from 'react';
import Link from 'next/link';

const LINK =
  'inline-flex min-h-[44px] items-center rounded-sm text-gw-ink-soft underline-offset-4 transition-colors duration-quick ' +
  'hover:text-gw-ink hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gw-rain-deep/50';

const Footer: React.FC = () => {
  return (
    <footer className="w-full border-t border-gw-stone/80 bg-gw-canvas text-body-s" data-gw-footer data-print-hide>
      <div className="mx-auto grid max-w-[1360px] grid-cols-1 gap-x-10 gap-y-3 px-4 py-6 sm:px-6 md:grid-cols-[minmax(0,1fr)_auto] md:items-center lg:px-8">
        <div className="flex min-w-0 flex-col gap-1 sm:flex-row sm:items-baseline sm:gap-4">
          <p className="shrink-0 text-[17px] font-semibold tracking-[-0.01em] text-gw-ink">
            <span className="text-gw-rain">GoWell</span> MY
          </p>
          <p className="text-caption text-gw-ink-soft">
            For planning only. GoWell MY doesn&apos;t book, diagnose or give medical clearance.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-0 md:justify-end">
          <nav aria-label="Legal" className="flex gap-6">
            <Link href="/privacy-policy" className={LINK}>Privacy Policy</Link>
            <Link href="/terms-of-service" className={LINK}>Terms of Service</Link>
          </nav>
          <p className="text-caption text-gw-ink-soft">© {new Date().getFullYear()} GoWell MY. All rights reserved.</p>
        </div>
      </div>
    </footer>
  );
};

export default Footer;
