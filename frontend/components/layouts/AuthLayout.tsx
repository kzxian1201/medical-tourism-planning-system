// frontend/components/layouts/AuthLayout.tsx
import React from 'react';
import LiquidGlassCard from '../ui/LiquidGlassCard';

interface AuthLayoutProps {
  children: React.ReactNode;
}

const AuthLayout: React.FC<AuthLayoutProps> = ({ children }) => {
  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <LiquidGlassCard className="max-w-md w-full p-8 sm:p-10 shadow-2xl border-white/20">
        {children}
      </LiquidGlassCard>
    </div>
  );
};

export default AuthLayout;