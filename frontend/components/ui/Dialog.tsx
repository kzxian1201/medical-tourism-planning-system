// frontend/components/ui/Dialog.tsx
// Accessible confirmation dialog (doc 03 §8.5). Replaces LiquidGlassModal for new
// surfaces; that file is left untouched (TD-12).
//   role="dialog" | "alertdialog", aria-modal, labelled and described,
//   focus moves in (Cancel first for destructive dialogs), Tab is trapped,
//   Escape cancels (except while pending), focus returns to the opener.
import React, { useEffect, useId, useRef } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import Button from './Button';
import { variants } from '../../motion/system';

interface DialogProps {
  isOpen: boolean;
  title: string;
  message?: React.ReactNode;
  onConfirm: () => void | Promise<void>;
  onCancel: () => void;
  confirmLabel: string;
  cancelLabel?: string;
  tone?: 'default' | 'danger';
  pending?: boolean;
}

const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])';

const Dialog: React.FC<DialogProps> = ({
  isOpen, title, message, onConfirm, onCancel, confirmLabel, cancelLabel = 'Cancel', tone = 'default', pending = false,
}) => {
  const titleId = useId();
  const descId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    openerRef.current = document.activeElement as HTMLElement | null;
    const first = tone === 'danger' ? cancelRef.current : confirmRef.current;
    const t = window.setTimeout(() => first?.focus(), 0);
    return () => {
      window.clearTimeout(t);
      openerRef.current?.focus?.();
    };
  }, [isOpen, tone]);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape' && !pending) {
      e.stopPropagation();
      onCancel();
      return;
    }
    if (e.key !== 'Tab' || !panelRef.current) return;
    const nodes = Array.from(panelRef.current.querySelectorAll<HTMLElement>(FOCUSABLE));
    if (nodes.length === 0) return;
    const firstNode = nodes[0];
    const lastNode = nodes[nodes.length - 1];
    if (e.shiftKey && document.activeElement === firstNode) { e.preventDefault(); lastNode.focus(); }
    else if (!e.shiftKey && document.activeElement === lastNode) { e.preventDefault(); firstNode.focus(); }
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-0 z-[80] flex items-end justify-center p-0 sm:items-center sm:p-6" onKeyDown={onKeyDown}>
          <motion.div
            className="absolute inset-0 bg-gw-ink/30"
            variants={variants.scrim} initial="initial" animate="animate" exit="exit"
            onClick={() => { if (!pending) onCancel(); }}
            aria-hidden="true"
          />
          <motion.div
            ref={panelRef}
            role={tone === 'danger' ? 'alertdialog' : 'dialog'}
            aria-modal="true"
            aria-labelledby={titleId}
            aria-describedby={message ? descId : undefined}
            data-veil="dialog"
            className="gw-veil relative z-[81] w-full max-w-[440px] rounded-t-veil p-6 text-left sm:rounded-veil sm:p-7"
            variants={variants.dialog} initial="initial" animate="animate" exit="exit"
          >
            <div>
              <h2 id={titleId} className="font-display text-[28px] font-semibold leading-tight text-gw-ink">{title}</h2>
              {message && <div id={descId} className="mt-3 text-body text-gw-ink-soft">{message}</div>}
              <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
                <Button ref={cancelRef} variant="secondary" onClick={onCancel} disabled={pending}>
                  {cancelLabel}
                </Button>
                <Button
                  ref={confirmRef}
                  variant={tone === 'danger' ? 'destructive' : 'primary'}
                  onClick={() => { void onConfirm(); }}
                  loading={pending}
                >
                  {confirmLabel}
                </Button>
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
};

export default Dialog;
