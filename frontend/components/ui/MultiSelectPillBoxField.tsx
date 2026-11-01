// frontend/components/ui/MultiSelectPillBoxField.tsx
import React from 'react';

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
}

const MultiSelectPillBoxField: React.FC<MultiSelectProps> = ({
  label,
  options,
  values,
  onChange,
  className = '',
  required = false
}) => {

  const toggle = (val: string | number) => {
    const exists = values.map(String).includes(String(val));

    const newValues = exists
      ? values.filter(v => String(v) !== String(val))
      : [...values, val];

    onChange(newValues);
  };

  return (
    <div className={`mb-4 ${className}`}>

      {label && (
        <label className="block text-gray-200 text-sm font-medium mb-3">
          {label}
          {required && <span className="text-red-500 ml-1">*</span>}
        </label>
      )}

      <div className="flex flex-wrap gap-3">
        {options.map((option) => {
          const isSelected = values.map(String).includes(String(option.value));

          return (
            <button
              key={option.value}
              type="button"
              onClick={() => toggle(option.value)}
              className={`
                px-4 py-2 rounded-full text-sm font-medium
                min-w-[120px] text-center select-none

                border border-white/10
                backdrop-blur-sm

                transition-all duration-200 ease-out

                hover:scale-[1.02] active:scale-[0.97]

                focus:outline-none focus:ring-2 focus:ring-primary

                ${isSelected
                  ? `
                    bg-white/15
                    border-white/20
                    text-white
                    shadow-md
                  `
                  : `
                    bg-white/5
                    text-gray-300
                    hover:bg-white/10
                    hover:text-white
                  `
                }
              `}
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </div>
  );
};

export default MultiSelectPillBoxField;