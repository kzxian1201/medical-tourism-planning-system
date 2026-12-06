// frontend/components/ui/Button.tsx
// GoWell MY buttons: explicit variants instead of free className overrides (doc 03 §8.1).
import React from 'react';

export type ButtonVariant = 'primary' | 'secondary' | 'quiet' | 'destructive' | 'inverse';
export type ButtonSize = 'sm' | 'md' | 'lg';

const BASE =
  'gw-ripple inline-flex items-center justify-center gap-2 font-semibold rounded-control select-none ' +
  'transition-[background-color,border-color,color,box-shadow,transform] duration-quick ease-standard ' +
  'active:scale-[0.98] active:duration-instant motion-reduce:active:scale-100 ' +
  'disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100 ' +
  'aria-disabled:cursor-not-allowed aria-disabled:opacity-60';

const VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-gw-rain text-white border border-transparent shadow-[inset_0_1px_0_rgb(255_255_255/0.14),0_1px_2px_rgb(44_65_71/0.18)] hover:bg-gw-rain-deep hover:shadow-[inset_0_1px_0_rgb(255_255_255/0.14),0_6px_16px_-8px_rgb(59_90_96/0.6)] active:shadow-press',
  secondary: 'bg-gw-rice/90 text-gw-ink border border-gw-control/80 hover:bg-white hover:border-gw-ink-soft hover:shadow-elev-1 active:shadow-press',
  quiet: 'bg-transparent text-gw-rain underline-offset-4 hover:underline hover:text-gw-rain-deep border border-transparent',
  destructive: 'bg-gw-block-bg text-gw-block-fg border border-gw-block-fg/40 hover:border-gw-block-fg',
  inverse: 'bg-transparent text-white border border-white/70 hover:bg-white/10',
};

const SIZES: Record<ButtonSize, string> = {
  sm: 'min-h-[36px] px-3 text-body-s',
  md: 'min-h-[44px] px-5 text-body',
  lg: 'min-h-[52px] px-7 text-body-l',
};

export const buttonClasses = (variant: ButtonVariant = 'primary', size: ButtonSize = 'md', extra = '') =>
  `${BASE} ${VARIANTS[variant]} ${SIZES[size]} ${extra}`.trim();

// React 19: `ref` is an ordinary prop, so no forwardRef is needed.
type ButtonProps = React.ComponentPropsWithRef<'button'> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  fullWidth?: boolean;
};

const Spinner = () => (
  <span aria-hidden="true"
        className="inline-block h-4 w-4 rounded-full border-2 border-current border-r-transparent motion-safe:animate-spin" />
);

const Button: React.FC<ButtonProps> = ({
  variant = 'primary', size = 'md', loading = false, fullWidth = false, className = '', children, type = 'button',
  disabled, ...rest
}) => (
  <button
    type={type}
    disabled={disabled || loading}
    aria-busy={loading || undefined}
    className={buttonClasses(variant, size, `${fullWidth ? 'w-full' : ''} ${className}`)}
    {...rest}
  >
    {loading && <Spinner />}
    {children}
  </button>
);

export default Button;
