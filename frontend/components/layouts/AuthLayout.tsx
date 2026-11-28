// frontend/components/layouts/AuthLayout.tsx
// One solid card beside a narrow editorial panel (no glass-in-glass; doc 07 §2).
// Phase 4: the card sits on the same still atmosphere as the workspace and arrives once.
import React from 'react';
import Link from 'next/link';
import BambooMotif from '../ui/BambooMotif';

interface AuthLayoutProps {
  children: React.ReactNode;
}

const AuthLayout: React.FC<AuthLayoutProps> = ({ children }) => (
  <div className="grid min-h-screen grid-cols-1 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
    <aside className="relative flex flex-col justify-between overflow-hidden bg-gw-ink px-6 py-6 text-white lg:px-12 lg:py-12">
      <BambooMotif className="pointer-events-none absolute -bottom-10 -right-16 h-[420px] w-[380px] opacity-70" />
      <Link href="/" className="relative z-10 flex items-center gap-2 text-[22px] font-semibold">
        <span className="text-gw-misty">GoWell</span>
        <span>MY</span>
      </Link>
      <div className="relative z-10 hidden max-w-sm lg:block">
        <p className="font-display text-display-l font-medium leading-tight">Clear plans start here.</p>
        <p className="mt-4 text-body-l text-white/80">
          Keep your details in one place, compare options side by side and make every decision yourself.
        </p>
      </div>
      <p className="relative z-10 hidden text-body-s text-white/70 lg:block">
        For planning only. GoWell MY doesn&apos;t book, diagnose or give medical clearance.
      </p>
    </aside>
    <div className="relative isolate flex items-start justify-center overflow-hidden px-4 py-10 sm:items-center sm:px-8">
      <div aria-hidden="true" className="gw-atmosphere" />
      <div className="w-full max-w-[480px] rounded-surface border border-gw-stone/80 bg-gw-rice p-6 shadow-paper motion-safe:animate-gw-rise sm:p-10">
        {children}
      </div>
    </div>
  </div>
);

export default AuthLayout;
