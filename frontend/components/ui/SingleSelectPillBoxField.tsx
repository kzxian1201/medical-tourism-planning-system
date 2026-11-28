// frontend/components/ui/SingleSelectPillBoxField.tsx
// Single-choice pills: the same look as the multi-select (aria-pressed + check icon).
import React, { useId } from 'react';
import { Check } from 'lucide-react';
import { pillClasses } from './MultiSelectPillBoxField';

interface Option {
  value: string | number;
  label: string;
}

interface SingleSelectProps {
  label?: string;
  options: Option[];
  value: string | number | null;
  onChange: (newValue: string | number) => void;
  className?: string;
  required?: boolean;
  hint?: React.ReactNode;
}

const SingleSelectPillBoxField: React.FC<SingleSelectProps> = ({
  label,
  options,
  value,
  onChange,
  className = '',
  required = false,
  hint
}) => {
  const labelId = useId();
  const hintId = useId();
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
        const isSelected = value === option.value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={isSelected}
            onClick={() => onChange(isSelected ? '' : option.value)}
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

export default SingleSelectPillBoxField;
