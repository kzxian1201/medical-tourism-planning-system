// frontend/components/ui/LiquidGlassButton.tsx
import React, { forwardRef } from "react";

const LiquidGlassButton = forwardRef<HTMLButtonElement, any>(
  ({ children, className = "", disabled, ...props }, ref) => {
    return (
      <button
        ref={ref}
        disabled={disabled}
        className={`
          relative px-6 py-3 rounded-xl overflow-hidden
          bg-white/10 border border-white/20
          backdrop-blur-md backdrop-saturate-150
          text-white font-medium
          shadow-[0_8px_25px_rgba(0,0,0,0.25)]
          transition-all duration-200
          will-change-transform
          hover:bg-white/20
          active:scale-[0.97]
          ${disabled ? "opacity-40 cursor-not-allowed" : ""}
          ${className}
        `}
        {...props}
      >
        <span className="relative z-10">{children}</span>
      </button>
    );
  }
);

LiquidGlassButton.displayName = "LiquidGlassButton";

export default LiquidGlassButton;