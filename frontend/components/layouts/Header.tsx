// frontend/components/layouts/Header.tsx
// Ink header band (OD-P2-03). The wordmark keeps the two spans the UI-claims test reads:
// "GoWell" then <span className="text-white">MY</span> (E04 TC-21).
// Static (not sticky): only the service-mode banner pins to the top, so two sticky bars
// never stack over the content or the focused element (UX-21, WCAG 2.4.11). For that
// reason there is no scroll-state treatment: the band scrolls away with the page.
//
// Phase 5: a taller band with a brand tile and a larger wordmark, a short descriptor on
// wide screens, clearer navigation type with a drawn underline for the current page, and
// a mobile menu that opens and closes on the shared motion tokens. The closed menu is
// `inert`, so it is out of the tab order and the accessibility tree while it animates.
//
// Final polish (2026-12-06): 16px navigation type, an 80px band on wide screens, the
// Aqua Splash accent for the current-page underline (5.9:1 against the ink band, used only
// as a non-text indicator) and ripple feedback on the action button.
import React, { useContext, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { Menu, X } from 'lucide-react';
import { SessionContext } from '../../contexts/SessionContext';

const FOCUS = 'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/80 focus-visible:ring-offset-2 focus-visible:ring-offset-gw-ink';

const NAV_LINK =
  `relative inline-flex min-h-[44px] items-center px-0.5 text-[16px] font-medium tracking-[0.01em] text-white/80 rounded-sm ${FOCUS} ` +
  'transition-colors duration-quick ease-standard hover:text-white ' +
  // The underline draws in from the centre on hover and stays for the current page.
  'after:absolute after:inset-x-0 after:bottom-2 after:h-[2px] after:origin-center after:scale-x-0 after:rounded-full after:bg-gw-aqua ' +
  'after:transition-transform after:duration-base after:ease-enter hover:after:scale-x-100 ' +
  'aria-[current=page]:text-white aria-[current=page]:after:scale-x-100';

const ACTION_BASE =
  `gw-ripple inline-flex min-h-[44px] items-center rounded-control px-5 text-[16px] font-semibold ${FOCUS} ` +
  'transition-[background-color,border-color,transform] duration-quick ease-standard active:scale-[0.98]';

const MOBILE_LINK =
  'flex min-h-[52px] items-center justify-between border-b border-white/10 text-body-l text-white/85 transition-colors duration-quick ' +
  'hover:text-white aria-[current=page]:font-semibold aria-[current=page]:text-white ' +
  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/80 focus-visible:ring-inset';

const BrandMark: React.FC = () => (
  <span aria-hidden="true"
        className="flex h-9 w-9 items-center justify-center rounded-[10px] border border-white/15 bg-white/[0.07] shadow-[inset_0_1px_0_rgb(255_255_255/0.12)] transition-colors duration-base group-hover:bg-white/[0.12]">
    <svg className="h-5 w-5 text-gw-misty" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 21c-4.5-2.8-8-6.3-8-10.4C4 7.5 6.2 5 9 5c1.3 0 2.3.6 3 1.6C12.7 5.6 13.7 5 15 5c2.8 0 5 2.5 5 5.6 0 4.1-3.5 7.6-8 10.4Z" />
      <path strokeLinecap="round" d="M12 9.5v6M9 12.5h6" />
    </svg>
  </span>
);

const Header: React.FC = () => {
  const { userId, authReady, signOut } = useContext(SessionContext) as any;
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState<boolean>(false);
  const router = useRouter();

  const isAuthenticated = authReady && userId;
  const showGetStartedLink = router.pathname !== '/plan';
  const current = (path: string): 'page' | undefined => (router.pathname === path ? 'page' : undefined);

  useEffect(() => {
    if (!isMobileMenuOpen) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setIsMobileMenuOpen(false); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isMobileMenuOpen]);

  // A route change closes the menu.
  useEffect(() => { setIsMobileMenuOpen(false); }, [router.pathname]);

  const close = () => setIsMobileMenuOpen(false);

  return (
    <header className="w-full bg-gw-ink text-white shadow-[inset_0_-1px_0_rgb(255_255_255/0.06)]" data-print-hide>
      <div className="mx-auto flex min-h-[68px] max-w-[1360px] items-center justify-between gap-6 px-4 sm:px-6 lg:min-h-[80px] lg:px-8">
        <Link href="/" className={`group flex items-center gap-3 rounded-md ${FOCUS}`}>
          <BrandMark />
          <span className="flex items-baseline gap-1.5 text-[24px] font-semibold leading-none tracking-[-0.01em] lg:text-[26px]">
            <span className="text-gw-misty">GoWell</span>
            <span className="text-white">MY</span>
          </span>
          <span aria-hidden="true" className="ml-1 hidden h-6 w-px bg-white/15 lg:block" />
          <span className="hidden text-body-s font-medium text-white/70 lg:block">Medical travel planning</span>
        </Link>

        <nav aria-label="Main" className="hidden items-center gap-8 md:flex">
          {authReady && (isAuthenticated ? (
            <>
              <Link href="/plan/history" className={NAV_LINK} aria-current={current('/plan/history')}>History</Link>
              <Link href="/profile" className={NAV_LINK} aria-current={current('/profile')}>Profile</Link>
              <button type="button" onClick={signOut} className={NAV_LINK}>Log out</button>
              {showGetStartedLink && (
                <Link href="/plan" className={`${ACTION_BASE} border border-white/60 text-white hover:border-white hover:bg-white/10`}>
                  New plan
                </Link>
              )}
            </>
          ) : (
            <>
              <Link href="/login" className={NAV_LINK} aria-current={current('/login')}>Log in</Link>
              <Link href="/register" className={`${ACTION_BASE} bg-white text-gw-ink hover:bg-gw-mist`}>
                Create account
              </Link>
            </>
          ))}
        </nav>

        <button
          type="button"
          onClick={() => setIsMobileMenuOpen((o) => !o)}
          className={`flex h-11 w-11 items-center justify-center rounded-control text-white transition-colors duration-quick hover:bg-white/10 md:hidden ${FOCUS}`}
          aria-label={isMobileMenuOpen ? 'Close menu' : 'Open menu'}
          aria-expanded={isMobileMenuOpen}
          aria-controls="mobile-nav"
        >
          {isMobileMenuOpen ? <X className="h-6 w-6" aria-hidden /> : <Menu className="h-6 w-6" aria-hidden />}
        </button>
      </div>

      {/* Always mounted so it can close smoothly; inert (and invisible) while closed. */}
      <div data-open={isMobileMenuOpen} className="gw-menu md:hidden" inert={!isMobileMenuOpen}>
        <div className="overflow-hidden">
          <nav id="mobile-nav" aria-label="Main" className="border-t border-white/10 px-4 pb-5 sm:px-6">
            <ul className="flex flex-col pt-1">
              {authReady && (isAuthenticated ? (
                <>
                  {showGetStartedLink && (
                    <li><Link href="/plan" onClick={close} className={`${MOBILE_LINK} font-semibold text-white`}>New plan</Link></li>
                  )}
                  <li><Link href="/plan/history" onClick={close} className={MOBILE_LINK} aria-current={current('/plan/history')}>History</Link></li>
                  <li><Link href="/profile" onClick={close} className={MOBILE_LINK} aria-current={current('/profile')}>Profile</Link></li>
                  <li>
                    <button type="button" onClick={() => { signOut(); close(); }} className={`${MOBILE_LINK} w-full text-left`}>
                      Log out
                    </button>
                  </li>
                </>
              ) : (
                <>
                  <li><Link href="/login" onClick={close} className={MOBILE_LINK} aria-current={current('/login')}>Log in</Link></li>
                  <li><Link href="/register" onClick={close} className={`${MOBILE_LINK} font-semibold text-white`}>Create account</Link></li>
                </>
              ))}
            </ul>
          </nav>
        </div>
      </div>
    </header>
  );
};

export default Header;
