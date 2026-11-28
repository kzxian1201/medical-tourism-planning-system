// frontend/components/ui/BambooMotif.tsx
// Decorative bamboo-shadow motif (doc 02 §6): static leaf silhouettes, no external asset.
import React from 'react';

const LEAVES = [
  'M20 150 C 60 120, 110 110, 170 118 C 115 128, 66 140, 20 150 Z',
  'M40 92 C 80 70, 128 62, 186 70 C 130 80, 84 90, 40 92 Z',
  'M70 196 C 104 170, 150 164, 196 172 C 150 182, 108 190, 70 196 Z',
  'M96 40 C 126 26, 160 22, 198 30 C 160 38, 128 42, 96 40 Z',
  'M8 112 C 30 96, 58 92, 92 96 C 60 104, 34 110, 8 112 Z',
];

const BambooMotif: React.FC<{ className?: string }> = ({ className = '' }) => (
  <svg viewBox="0 0 200 220" className={className} aria-hidden="true" focusable="false">
    <defs>
      <filter id="gw-soft" x="-20%" y="-20%" width="140%" height="140%">
        <feGaussianBlur stdDeviation="3" />
      </filter>
    </defs>
    <g fill="#7F9580" fillOpacity="0.16" filter="url(#gw-soft)">
      <path d="M150 0 C 146 70, 150 140, 158 220 L 162 220 C 156 140, 152 70, 156 0 Z" />
      {LEAVES.map((d) => <path key={d} d={d} />)}
    </g>
  </svg>
);

export default BambooMotif;
