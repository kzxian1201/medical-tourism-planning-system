// frontend/components/ui/LiquidGlassCard.tsx
import React from "react";
import { useLiquidGlass } from "../../hooks/useLiquidGlass";

interface LiquidGlassCardProps {
  children: React.ReactNode;
  className?: string;
  onClick?: () => void;
  clickable?: boolean;
}

const LiquidGlassCard = React.forwardRef<HTMLElement, LiquidGlassCardProps>(
  ({ children, className = "", onClick, clickable }, forwardedRef) => {
    
    const isInteractive = clickable || !!onClick;
    const Component = isInteractive ? "button" : "div";
    const { ref: glassRef, handleMove, handleLeave } = useLiquidGlass();

    const setRefs = (node: any) => {
      glassRef.current = node;
      if (typeof forwardedRef === 'function') {
        forwardedRef(node);
      } else if (forwardedRef) {
        forwardedRef.current = node;
      }
    };

    return (
      <Component
        ref={setRefs}
        onClick={onClick}
        onMouseMove={handleMove}
        onMouseLeave={handleLeave}
        className={`
          relative w-full text-left rounded-2xl overflow-hidden
          bg-white/10 border border-white/20
          backdrop-blur-xl backdrop-saturate-150
          shadow-[0_12px_40px_rgba(0,0,0,0.25)]
          transition-all duration-300 ease-in-out
          animate-breathe-light
          ${isInteractive ? "cursor-pointer hover:scale-[1.01] hover:shadow-2xl active:scale-[0.97]" : ""}
          ${className}
        `}
      >
        <div
          className="absolute inset-0 bg-gradient-to-br from-white/40 via-white/10 to-transparent opacity-40 pointer-events-none"
          style={{
            background: 'radial-gradient(circle at var(--x, 50%) var(--y, 50%), rgba(255,255,255,0.2) 0%, transparent 50%)'
          }}
        />
        <div className="relative z-10">{children}</div>
      </Component>
    );
  }
);

LiquidGlassCard.displayName = "LiquidGlassCard";

export default LiquidGlassCard;