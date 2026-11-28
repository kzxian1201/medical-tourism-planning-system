// frontend/components/ui/Notice.tsx
// Callouts (Notice) and empty states (EmptyState). Calm, specific, one next action.
import React from 'react';
import { CircleAlert, Info, OctagonX, CircleCheck } from 'lucide-react';
import { TONE_CLASSES, type StatusTone } from './StatusBadge';
import BambooMotif from './BambooMotif';

const ICONS = { pass: CircleCheck, incomplete: CircleAlert, block: OctagonX, info: Info } as const;

interface NoticeProps {
  tone?: StatusTone;
  title?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
  role?: string;
  action?: React.ReactNode;
}

export const Notice: React.FC<NoticeProps> = ({ tone = 'info', title, children, className = '', role, action }) => {
  const Icon = ICONS[tone];
  return (
    <div role={role} className={`flex gap-3 rounded-surface border border-l-4 px-4 py-3 motion-safe:animate-gw-rise ${TONE_CLASSES[tone]} ${className}`}>
      <Icon className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
      <div className="min-w-0 flex-1 space-y-1">
        {title && <p className="text-body font-semibold">{title}</p>}
        {children && <div className="text-body-s text-gw-ink">{children}</div>}
        {action && <div className="pt-2">{action}</div>}
      </div>
    </div>
  );
};

interface EmptyStateProps {
  title: React.ReactNode;
  children?: React.ReactNode;
  action?: React.ReactNode;
  motif?: boolean;
  className?: string;
  headingLevel?: 'h1' | 'h2' | 'h3';
}

export const EmptyState: React.FC<EmptyStateProps> = ({ title, children, action, motif = true, className = '', headingLevel = 'h2' }) => {
  const Heading = headingLevel;
  return (
    <div className={`relative overflow-hidden rounded-surface border border-gw-stone/80 bg-gw-rice px-6 py-12 text-center shadow-elev-1 motion-safe:animate-gw-rise sm:px-10 ${className}`}>
      {motif && <BambooMotif className="pointer-events-none absolute -right-10 -top-10 h-64 w-64 opacity-60" />}
      <div className="relative mx-auto max-w-xl space-y-3">
        <Heading className="font-display text-display-m font-semibold text-gw-ink">{title}</Heading>
        {children && <div className="text-body text-gw-ink-soft">{children}</div>}
        {action && <div className="pt-3">{action}</div>}
      </div>
    </div>
  );
};

export default Notice;
