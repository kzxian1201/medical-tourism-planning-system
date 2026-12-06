// frontend/components/ui/MultiSelectPillBoxField.tsx
// Toggle pills (doc 03 §8.3): aria-pressed + check icon, never colour alone.
// The selected pill keeps the class token `bg-white/15`: the frozen B3 journey reads it
// to decide whether "Wheelchair accessible" is already selected (E04 TC-05). It has no
// visual effect here: the sage fill is applied through the `aria-pressed:` variant,
// which Tailwind emits after plain utilities, so it always wins.
import React, { useId } from 'react';
import { Check } from 'lucide-react';

interface Option {
  value: string | number;
  label: string;
}

interface MultiSelectProps {
  label?: string
  options: Option[];
  values: (string | number)[];
  onChange: (newValues: (string | number)[]) => void;
  className?: string;
  required?: boolean;
  hint?: React.ReactNode;
}

export const pillClasses = (selected: boolean) => `
  gw-ripple inline-flex min-h-[44px] items-center gap-1.5 rounded-full border px-4 py-2 text-body-s font-medium text-left
  transition-[background-color,border-color,color] duration-quick ease-standard
  ${selected
    ? 'bg-white/15 aria-pressed:bg-gw-sagemist border-2 border-gw-decision text-gw-ink shadow-[0_0_0_3px_rgb(117_207_201/0.28)]'
    : 'bg-gw-rice border-gw-control text-gw-ink hover:border-gw-ink-soft hover:bg-white'}
`;

const MultiSelectPillBoxField: React.FC<MultiSelectProps> = ({
  label,
  options,
  values,
  onChange,
  className = '',
  required = false,
  hint
}) => {
  const labelId = useId();
  const hintId = useId();

  const toggle = (val: string | number) => {
    const exists = values.map(String).includes(String(val));
    const newValues = exists
      ? values.filter(v => String(v) !== String(val))
      : [...values, val];
    onChange(newValues);
  };

  return (
    <div className={`mb-2 ${className}`}>
      {label && (
        <p id={labelId} className="mb-1.5 block text-body-s font-semibold text-gw-ink">
          {label}
          {required && <span className="ml-1 text-gw-block-fg" aria-hidden="true">*</span>}
        </p>
      )}
      {hint && <p id={hintId} className="mb-3 max-w-[60ch] text-body-s text-gw-ink-soft text-pretty">{hint}</p>}

      <div role="group" aria-labelledby={label ? labelId : undefined} aria-describedby={hint ? hintId : undefined} className={`flex flex-wrap gap-2.5 ${label && !hint ? 'mt-3' : ''}`}>
        {options.map((option) => {
          const isSelected = values.map(String).includes(String(option.value));
          return (
            <button
              key={option.value}
              type="button"
              aria-pressed={isSelected}
              onClick={() => toggle(option.value)}
              className={pillClasses(isSelected)}
            >
              {isSelected && <Check className="h-4 w-4 shrink-0 text-gw-decision" aria-hidden />}
              {option.label}
            </button>
          );
        })}
      </div>
    </div>
  );
};

export default MultiSelectPillBoxField;
