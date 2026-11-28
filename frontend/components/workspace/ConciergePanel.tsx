// frontend/components/workspace/ConciergePanel.tsx
// AI Concierge, on the veil (glass) material. One instance in the DOM, three placements
// (styles/globals.css .gw-concierge): docked beside the work at >=1024px, a floating drawer
// at 640-1023px, a bottom sheet below 640px that stops under the top stack so the
// service-mode banner stays visible. One instance keeps the composer unique for the B3
// locators (placeholder, TRANSMIT).
//
// Phase 4: open and close slide on the shared motion tokens; closed placements are
// visibility:hidden after the slide, so they leave the tab order. Opening below 1024px
// moves focus into the panel and closing returns it to the control that opened it.
//
// Phase 5: below 1024px the open panel is modal (a scrim covers the page), so it is a
// dialog: role="dialog" + aria-modal, Tab and Shift+Tab stay inside it, and the page behind
// does not scroll. Docked at >=1024px it stays a non-modal complementary panel.
import React, { useCallback, useEffect, useRef, useSyncExternalStore } from 'react';
import { X } from 'lucide-react';
import ChatHistory from '../displays/ChatHistory';
import Button from '../ui/Button';
import { ChatMessage } from '../../types/agent';
import { PLANNING_DISCLAIMER } from '../../lib/planView';

// Example requests fill the composer; they never send on their own (WCAG 3.2.2).
export const EXAMPLE_REQUESTS = [
  'I need a knee replacement in Kuala Lumpur. I use a wheelchair.',
  'Health screening in Penang for two days, travelling from Kota Kinabalu.',
  'Cataract surgery in Johor Bahru; I am travelling from Singapore.',
];

const OVERLAY_QUERY = '(max-width: 1023.98px)';
const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

// One media-query subscription; false on the server, so the docked markup is the default.
const subscribeOverlay = (onChange: () => void) => {
  const mq = window.matchMedia(OVERLAY_QUERY);
  mq.addEventListener('change', onChange);
  return () => mq.removeEventListener('change', onChange);
};
const useIsOverlay = () => useSyncExternalStore(
  subscribeOverlay, () => window.matchMedia(OVERLAY_QUERY).matches, () => false,
);

interface ConciergePanelProps {
  messages: ChatMessage[];
  streamingContent: string;
  isLoading: boolean;
  agentStatus: string;
  inputVal: string;
  setInputVal: (v: string) => void;
  onSubmit: (e: React.SyntheticEvent) => void;
  placeholder: string;
  inputDisabled: boolean;
  disabledReason: string;
  showWelcome: boolean;
  awaitingDecision: boolean;
  open: boolean;
  onClose: () => void;
  footer?: React.ReactNode;
}

const ConciergePanel: React.FC<ConciergePanelProps> = ({
  messages, streamingContent, isLoading, agentStatus, inputVal, setInputVal, onSubmit, placeholder,
  inputDisabled, disabledReason, showWelcome, awaitingDecision, open, onClose, footer,
}) => {
  const inputRef = useRef<HTMLInputElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);
  const panelRef = useRef<HTMLElement>(null);
  const isOverlay = useIsOverlay();
  const isModal = open && isOverlay;

  // Keep Tab inside the open overlay (the scrim already blocks pointer use of the page).
  const onPanelKeyDown = useCallback((e: React.KeyboardEvent) => {
    if (!isModal || e.key !== 'Tab' || !panelRef.current) return;
    const nodes = Array.from(panelRef.current.querySelectorAll<HTMLElement>(FOCUSABLE))
      .filter((el) => el.getClientRects().length > 0);
    if (nodes.length === 0) return;
    const first = nodes[0];
    const last = nodes[nodes.length - 1];
    const active = document.activeElement;
    if (e.shiftKey && (active === first || !panelRef.current.contains(active))) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && active === last) { e.preventDefault(); first.focus(); }
  }, [isModal]);

  // The page behind a modal sheet doesn't scroll.
  useEffect(() => {
    if (!isModal) return;
    const root = document.documentElement;
    const previous = root.style.overflow;
    root.style.overflow = 'hidden';
    return () => { root.style.overflow = previous; };
  }, [isModal]);

  // Escape closes the overlay placements.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  // Focus in on open, back to the opener on close (overlay placements only).
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia(OVERLAY_QUERY).matches) return;
    if (open) {
      openerRef.current = document.activeElement as HTMLElement | null;
      const target = inputRef.current && !inputRef.current.disabled ? inputRef.current : closeRef.current;
      // After the first frame so the element is visible (visibility flips with the slide).
      const id = window.requestAnimationFrame(() => target?.focus({ preventScroll: true }));
      return () => window.cancelAnimationFrame(id);
    }
    openerRef.current?.focus?.({ preventScroll: true });
    openerRef.current = null;
    return undefined;
  }, [open]);

  return (
    <>
      <div className="gw-scrim" data-open={open} aria-hidden="true" onClick={onClose} />
      <aside
        ref={panelRef}
        id="concierge"
        aria-label={isModal ? undefined : 'Concierge'}
        aria-labelledby={isModal ? 'concierge-title' : undefined}
        role={isModal ? 'dialog' : undefined}
        aria-modal={isModal || undefined}
        onKeyDown={onPanelKeyDown}
        data-open={open}
        data-veil="panel"
        className="gw-veil gw-concierge overflow-hidden lg:sticky lg:top-14 lg:h-[calc(100vh-5rem)] lg:rounded-veil"
      >
        {/* Grabber: a visual cue for the sheet on small screens. */}
        <span aria-hidden="true" className="mx-auto mt-2 block h-1 w-10 rounded-full bg-gw-ink/20 sm:hidden" />

        <header className="flex items-start justify-between gap-3 px-5 pb-3 pt-3 sm:pt-5">
          <div>
            <h2 id="concierge-title" className="font-display text-[26px] font-semibold leading-tight text-gw-ink">Concierge</h2>
            <p className="text-caption text-gw-ink-soft">Suggests options and answers questions. You decide.</p>
          </div>
          <button ref={closeRef} type="button" onClick={onClose} aria-label="Close concierge"
                  className="-mr-2 flex h-11 w-11 items-center justify-center rounded-full text-gw-ink-soft transition-colors duration-quick hover:bg-white/60 hover:text-gw-ink lg:hidden">
            <X className="h-5 w-5" aria-hidden />
          </button>
        </header>
        <div aria-hidden="true" className="mx-5 h-px bg-gradient-to-r from-transparent via-gw-stone to-transparent" />

        <ChatHistory messages={messages} streamingContent={streamingContent} isLoading={isLoading} agentStatus={agentStatus}>
          {showWelcome && (
            <div className="mb-6 motion-safe:animate-gw-rise">
              <p className="font-display text-[24px] font-semibold leading-snug text-gw-ink">What are you looking into?</p>
              <p className="mt-2 text-body-s text-gw-ink">
                Tell me the treatment and where in Malaysia you&apos;d like to have it. I&apos;ll work from your
                requirements and stop whenever there&apos;s a choice to make.
              </p>
              <p className="mt-2 text-body-s text-gw-ink-soft">
                I can&apos;t book, give medical advice or confirm prices. Demo options use synthetic data.
              </p>
              <p className="mt-4 text-body-s font-semibold text-gw-ink">Or start from an example</p>
              <ul className="mt-2 divide-y divide-gw-stone/60 rounded-surface gw-plate">
                {EXAMPLE_REQUESTS.map((ex) => (
                  <li key={ex}>
                    <button
                      type="button"
                      disabled={inputDisabled}
                      onClick={() => { setInputVal(ex); inputRef.current?.focus(); }}
                      className="w-full px-3.5 py-2.5 text-left text-body-s text-gw-ink transition-colors duration-quick first:rounded-t-surface last:rounded-b-surface hover:bg-white hover:text-gw-rain-deep disabled:opacity-50"
                    >
                      {ex}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </ChatHistory>

        {awaitingDecision && !isLoading && (
          <p role="status" className="mx-5 mb-2 flex items-center gap-2 text-body-s font-semibold text-gw-rain-deep motion-safe:animate-gw-fade">
            <span aria-hidden="true" className="h-2 w-2 shrink-0 rounded-full bg-gw-rain" />
            Waiting for your choice. Pick one of the options, or regenerate them.
          </p>
        )}
        {footer}

        <div className="px-3 pb-3 pt-1 sm:px-4 sm:pb-4">
          <div className="gw-plate rounded-surface p-3">
            <form onSubmit={onSubmit} className="flex gap-2">
              <label htmlFor="concierge-input" className="sr-only">Your message to the concierge</label>
              <input
                id="concierge-input"
                ref={inputRef}
                type="text"
                value={inputVal}
                onChange={(e) => setInputVal(e.target.value)}
                placeholder={placeholder}
                disabled={inputDisabled}
                aria-describedby={inputDisabled && disabledReason ? 'composer-reason' : undefined}
                autoComplete="off"
                className="min-h-[44px] min-w-0 flex-1 rounded-control border border-gw-control/80 bg-white px-3.5 text-body text-gw-ink transition-[border-color,box-shadow] duration-quick placeholder:text-gw-muted focus:border-gw-rain-deep focus:outline-none focus:ring-2 focus:ring-gw-rain-deep/25 disabled:bg-gw-plate disabled:opacity-70"
              />
              <Button type="submit" disabled={inputDisabled || !inputVal.trim()}>
                TRANSMIT
              </Button>
            </form>
            {inputDisabled && disabledReason && (
              <p id="composer-reason" className="mt-2 text-caption text-gw-ink-soft">{disabledReason}</p>
            )}
            <p data-plan-disclaimer className="mt-2 text-caption text-gw-ink-soft">{PLANNING_DISCLAIMER}</p>
          </div>
        </div>
      </aside>
    </>
  );
};

export default ConciergePanel;
