// frontend/components/ui/LoadingSpinner.tsx
import React, { useState, useEffect } from 'react';

interface LoadingSpinnerProps {
  message?: string;
  messageType?: string;
}

// Plain status text only (WS-07 S-1..S-11): no encryption, vault, accreditation,
// clinical-safety or accuracy claims. The former per-department lists had
// no caller and were removed; unknown message types use the default list.
const STREAMING_STEPS: Record<string, string[]> = {
  auth: [
    "Signing you in...",
    "Checking your account..."
  ],
  'profile-load': [
    "Loading your details..."
  ],
  default: [
    "Loading...",
    "Please wait..."
  ]
};

const LoadingSpinner: React.FC<LoadingSpinnerProps> = ({
  message,
  messageType = "default"
}) => {
  const [currentStepIndex, setCurrentStepIndex] = useState<number>(0);
  const steps = STREAMING_STEPS[messageType] || STREAMING_STEPS.default;

  useEffect(() => {
    setCurrentStepIndex(0);
    const interval = setInterval(() => {
      setCurrentStepIndex((prev) => (prev + 1) % steps.length);
    }, 2500);

    return () => clearInterval(interval);
  }, [messageType, steps]);

  const activeText = message || steps[currentStepIndex];

  return (
    <div className="flex flex-col items-center justify-center p-8 space-y-4 animate-in fade-in duration-500">
      <div className="relative flex items-center justify-center">
        <div className="absolute h-16 w-16 rounded-full bg-emerald-500/10 animate-ping" />
        <div className="h-12 w-12 rounded-full border-2 border-white/10 border-t-emerald-400 animate-spin backdrop-blur-md shadow-[0_0_15px_rgba(52,211,153,0.3)]" />
      </div>

      <div className="text-center space-y-1">
        <p className="text-gray-200 text-sm font-mono tracking-wide flex items-center justify-center gap-2">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          {activeText}
        </p>
      </div>
    </div>
  );
};

export default LoadingSpinner;