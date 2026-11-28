// frontend/components/ui/StatusBadge.tsx
// Status is never shown by colour alone: icon + text + colour pair (doc 02 §3.2).
import React from 'react';
import { CircleCheck, CircleAlert, OctagonX, Info } from 'lucide-react';

export type StatusTone = 'pass' | 'incomplete' | 'block' | 'info';

export const TONE_CLASSES: Record<StatusTone, string> = {
  pass: 'bg-gw-pass-bg text-gw-pass-fg border-gw-pass-fg/40',
  incomplete: 'bg-gw-incomplete-bg text-gw-incomplete-fg border-gw-incomplete-fg/40',
  block: 'bg-gw-block-bg text-gw-block-fg border-gw-block-fg/40',
  info: 'bg-gw-info-bg text-gw-info-fg border-gw-info-fg/40',
};

const ICONS: Record<StatusTone, React.ComponentType<{ className?: string; 'aria-hidden'?: boolean }>> = {
  pass: CircleCheck,
  incomplete: CircleAlert,
  block: OctagonX,
  info: Info,
};

interface StatusBadgeProps {
  tone: StatusTone;
  children: React.ReactNode;
  className?: string;
}

const StatusBadge: React.FC<StatusBadgeProps> = ({ tone, children, className = '' }) => {
  const Icon = ICONS[tone];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-control border px-2.5 py-1 text-body-s font-semibold ${TONE_CLASSES[tone]} ${className}`}>
      <Icon className="h-4 w-4 shrink-0" aria-hidden />
      <span>{children}</span>
    </span>
  );
};

export default StatusBadge;
