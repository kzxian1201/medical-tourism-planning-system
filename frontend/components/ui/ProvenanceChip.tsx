// frontend/components/ui/ProvenanceChip.tsx
// Where a value comes from, in the exact words of lib/planView.ts (SOURCE_LABELS / AMOUNT_LABELS).
import React from 'react';
import { BadgeInfo } from 'lucide-react';

export type ProvenanceKind = 'synthetic' | 'kb' | 'ai' | 'estimate' | 'unknown';

const KIND_CLASSES: Record<ProvenanceKind, string> = {
  synthetic: 'text-gw-incomplete-fg bg-gw-incomplete-bg border-gw-incomplete-fg/30',
  kb: 'text-gw-inkblue bg-gw-info-bg border-gw-inkblue/30',
  ai: 'text-gw-inkblue bg-gw-info-bg border-gw-inkblue/30',
  estimate: 'text-gw-sandink bg-gw-paper border-gw-sandink/30',
  unknown: 'text-gw-ink-soft bg-gw-rice border-gw-stone',
};

interface ProvenanceChipProps {
  kind: ProvenanceKind;
  children: React.ReactNode;
}

const ProvenanceChip: React.FC<ProvenanceChipProps> = ({ kind, children }) => (
  <span className={`inline-flex items-center gap-1 rounded-control border px-2 py-0.5 text-body-s font-medium ${KIND_CLASSES[kind]}`}>
    <BadgeInfo className="h-3.5 w-3.5 shrink-0" aria-hidden />
    <span>{children}</span>
  </span>
);

export default ProvenanceChip;
