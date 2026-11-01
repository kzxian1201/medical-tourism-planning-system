// frontend/components/ui/SingleSelectPillBoxField.tsx
import React from 'react';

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
}

const SingleSelectPillBoxField: React.FC<SingleSelectProps> = ({
  label,
  options,
  value,
  onChange,
  className = '',
  required = false
}) => {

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
          const isSelected = value === option.value;

          return (
            <button
              key={option.value}
              type="button"
              onClick={() =>
                onChange(isSelected ? '' : option.value)
              }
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

export default SingleSelectPillBoxField;