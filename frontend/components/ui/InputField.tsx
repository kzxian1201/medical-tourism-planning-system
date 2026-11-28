// frontend/components/ui/InputField.tsx
// FormField: label above, optional hint, inline error; hint and error are linked with
// aria-describedby and the field is marked aria-invalid (doc 03 §8.2).
// `name` doubles as `id`: B3 and the profile tests rely on these names.
import React, { useState } from 'react';
import { Eye, EyeOff, CircleAlert } from 'lucide-react';

interface InputFieldProps {
  label: string;
  type?: string;
  name: string;
  value: string | number;
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  placeholder?: string;
  className?: string;
  required?: boolean;
  error?: string | null | boolean;
  autoComplete?: string;
  hint?: React.ReactNode;
  inputMode?: React.HTMLAttributes<HTMLInputElement>['inputMode'];
  spellCheck?: boolean;
  inputClassName?: string;
  min?: string | number;
}

const InputField: React.FC<InputFieldProps> = ({
  label,
  type = 'text',
  name,
  value,
  onChange,
  placeholder,
  className = '',
  required = false,
  error = null,
  autoComplete,
  hint,
  inputMode,
  spellCheck,
  inputClassName = '',
  min,
}) => {
  const [isPasswordVisible, setIsPasswordVisible] = useState<boolean>(false);
  const isPasswordInput = type === 'password';
  const inputType = isPasswordInput && isPasswordVisible ? 'text' : type;
  const hintId = hint ? `${name}-hint` : undefined;
  const errorText = typeof error === 'string' && error ? error : null;
  const errorId = errorText ? `${name}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(' ') || undefined;
  // A trailing "(Optional)" in the label is shown as a quiet tag, so optional fields read the
  // same everywhere. It stays part of the label text, so assistive tech still announces it.
  const optionalMatch = /^(.*?)\s*\((Optional)\)$/.exec(label);
  const labelMain = optionalMatch ? optionalMatch[1] : label;

  return (
    <div className={`min-w-0 ${className.includes('mb-') ? '' : 'mb-5'} ${className}`}>
      <label htmlFor={name} className="mb-1.5 flex flex-wrap items-baseline gap-x-2 text-body-s font-semibold text-gw-ink">
        <span>
          {labelMain}
          {required && <span className="ml-1 text-gw-block-fg" aria-hidden="true">*</span>}
        </span>
        {optionalMatch && <span className="text-[13px] font-normal text-gw-ink-soft">(Optional)</span>}
      </label>

      <div className={`relative ${inputClassName}`}>
        <input
          id={name}
          name={name}
          type={inputType}
          value={value}
          onChange={onChange}
          placeholder={placeholder}
          required={required}
          autoComplete={autoComplete}
          inputMode={inputMode}
          spellCheck={spellCheck}
          min={min}
          aria-invalid={errorText ? true : undefined}
          aria-describedby={describedBy}
          className={`tabular block min-h-[44px] w-full rounded-control border bg-gw-rice px-3.5 py-2.5 text-body text-gw-ink
            placeholder:text-gw-muted transition-[border-color,box-shadow] duration-quick ease-standard
            hover:border-gw-ink-soft focus:border-gw-rain-deep focus:outline-none focus:ring-2 focus:ring-gw-rain-deep/30
            ${errorText || error === true ? 'border-2 border-gw-block-fg' : 'border-gw-control'}
            ${isPasswordInput ? 'pr-12' : ''}`}
        />

        {isPasswordInput && (
          <button
            type="button"
            onClick={() => setIsPasswordVisible((v) => !v)}
            className="absolute right-1 top-1/2 flex h-10 w-10 -translate-y-1/2 items-center justify-center rounded-control text-gw-ink-soft hover:text-gw-ink"
            aria-label={isPasswordVisible ? 'Hide password' : 'Show password'}
            aria-pressed={isPasswordVisible}
          >
            {isPasswordVisible ? <EyeOff className="h-5 w-5" aria-hidden /> : <Eye className="h-5 w-5" aria-hidden />}
          </button>
        )}
      </div>
      {hint && <p id={hintId} className="mt-1.5 max-w-[60ch] text-body-s text-gw-ink-soft text-pretty">{hint}</p>}
      {errorText && (
        <p id={errorId} className="mt-1.5 flex items-center gap-1.5 text-body-s text-gw-block-fg">
          <CircleAlert className="h-4 w-4 shrink-0" aria-hidden />
          {errorText}
        </p>
      )}
    </div>
  );
};

export default InputField;
