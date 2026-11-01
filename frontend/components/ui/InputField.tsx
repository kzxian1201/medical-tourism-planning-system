// frontend/components/ui/InputField.tsx
import React, { useState } from 'react';
import { FaEye, FaEyeSlash } from 'react-icons/fa';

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
  autoComplete
}) => {
  const [isPasswordVisible, setIsPasswordVisible] = useState<boolean>(false);
  const isPasswordInput = type === 'password';

  const inputType = isPasswordInput && isPasswordVisible ? 'text' : type;

  const togglePasswordVisibility = () => {
    setIsPasswordVisible(!isPasswordVisible);
  };

  return (
    <div className={`mb-4 ${className}`}>
      <label htmlFor={name} className="block text-gray-200 text-sm font-bold mb-2">
        {label}
        {required && <span className="text-red-600 ml-1">*</span>}
      </label>
      
      <div className="relative">
        <input
          id={name}
          name={name}
          type={inputType}
          value={value}
          onChange={onChange}
          placeholder={placeholder}
          required={required}
          autoComplete={autoComplete}
          className={`
            w-full px-4 py-3 rounded-xl

            bg-white/5 backdrop-blur-sm
            border border-white/20

            text-gray-100

            transition-all duration-200 ease-out

            hover:bg-white/10
            focus:bg-white/10
            focus:ring-2 focus:ring-white/20
            focus:scale-[1.01]

            ${error ? "border-red-400/40 focus:ring-red-400/30" : ""}
            ${isPasswordInput ? "pr-10" : ""}
          `}
        />
        
        {isPasswordInput && (
          <button
            type="button"
            onClick={togglePasswordVisibility}
            className="
              absolute right-0 top-1/2 transform -translate-y-1/2 pr-3 flex items-center
              text-gray-400
              focus:outline-none focus:ring-2 focus:ring-primary focus:ring-opacity-75
              transition-all duration-200
            "
            aria-label={isPasswordVisible ? "Hide password" : "Show password"}
          >
            {isPasswordVisible ? (
              <FaEyeSlash className="h-5 w-5" />
            ) : (
              <FaEye className="h-5 w-5" />
            )}
          </button>
        )}
      </div>
    </div>
  );
};

export default InputField;