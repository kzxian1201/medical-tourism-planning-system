// frontend/components/ui/Surface.tsx
// The materials of the "Rain & Paper" system (styles/globals.css, material hierarchy):
//   Surface       - solid, readable work (the decision stage, forms)
//   Veil          - glass for what floats over the work. One material, explicit jobs:
//                   panel (concierge), float (floating opener), dialog, popover.
//   DocumentSheet - paper: the requirements slip and the final plan
//   Atmosphere    - the still environment behind glass, so the veil has something to refract
import React from 'react';
import BambooMotif from './BambooMotif';

type Common = {
  as?: keyof React.JSX.IntrinsicElements;
  className?: string;
  children?: React.ReactNode;
} & React.HTMLAttributes<HTMLElement>;

export const Surface: React.FC<Common> = ({ as = 'div', className = '', children, ...rest }) =>
  React.createElement(as, {
    className: `bg-gw-rice border border-gw-stone/80 rounded-surface ${className}`, ...rest,
  }, children);

export type VeilVariant = 'panel' | 'float' | 'dialog' | 'popover';

export const VEIL_RADIUS: Record<VeilVariant, string> = {
  panel: 'rounded-veil',
  float: 'rounded-full',
  dialog: 'rounded-veil',
  popover: 'rounded-surface',
};

/** Class string for the veil material, for elements that cannot be wrapped (e.g. a <button>). */
export const veilClasses = (variant: VeilVariant = 'panel', extra = '') =>
  `gw-veil ${VEIL_RADIUS[variant]} ${extra}`.trim();

export const Veil: React.FC<Common & { variant?: VeilVariant }> = ({
  as = 'div', variant = 'panel', className = '', children, ...rest
}) => React.createElement(as, { className: veilClasses(variant, className), 'data-veil': variant, ...rest }, children);

export const DocumentSheet: React.FC<Common> = ({ as = 'div', className = '', children, ...rest }) =>
  React.createElement(as, { className: `gw-paper ${className}`, ...rest }, children);

/** Decorative, static. Place inside a `relative isolate` container. */
export const Atmosphere: React.FC<{ motif?: 'right' | 'none' }> = ({ motif = 'right' }) => (
  <div className="gw-atmosphere" aria-hidden="true" data-print-hide>
    {motif === 'right' && (
      <BambooMotif className="absolute -right-24 top-24 h-[720px] w-[640px] opacity-80" />
    )}
  </div>
);

export default Surface;
