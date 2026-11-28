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
    "One moment…"
  ],
  'profile-load': [
    "Loading your profile…"
  ],
  default: [
    "Loading…"
  ]
};

// A calm, single indicator: the ring turns only when reduced motion is not requested.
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
    <div className="flex flex-col items-center justify-center gap-4 p-8" role="status">
      <div
        aria-hidden="true"
        className="h-10 w-10 rounded-full border-2 border-gw-stone border-t-gw-rain motion-safe:animate-spin"
      />
      <p className="text-center text-body-s text-gw-ink-soft">{activeText}</p>
    </div>
  );
};

export default LoadingSpinner;
