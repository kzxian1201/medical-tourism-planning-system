// frontend/pages/index.tsx
import React, { useContext, useEffect, useState } from 'react';
import Link from 'next/link';
import LiquidGlassButton from '../components/ui/LiquidGlassButton';
import LiquidGlassCard from '../components/ui/LiquidGlassCard';
import { SessionContext } from '../contexts/SessionContext';
import { ShieldCheckIcon, GlobeAltIcon, ServerStackIcon } from '@heroicons/react/24/solid';

const Home: React.FC = () => {
  const { userId, authReady } = useContext(SessionContext) as any;
  const isAuthenticated = authReady && userId;
  const [currentTime, setCurrentTime] = useState<string>('');

  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setCurrentTime(now.toUTCString().replace('GMT', 'UTC'));
    };
    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  return (
    <section className="flex-grow flex flex-col items-center justify-center text-center px-4 py-16 sm:py-20 md:py-28 lg:py-32 w-full">
      
      <div className="mb-8 flex items-center justify-center gap-3 bg-gray-900/60 border border-emerald-500/30 px-5 py-2 rounded-full backdrop-blur-md animate-in fade-in slide-in-from-top-4 duration-700 shadow-[0_0_15px_rgba(16,185,129,0.1)]">
        <span className="relative flex h-3 w-3">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
          <span className="relative inline-flex rounded-full h-3 w-3 bg-emerald-500"></span>
        </span>
        <span className="text-xs sm:text-sm font-mono text-emerald-400 tracking-wider">
          SYSTEM LIVE: CONNECTED TO GLOBAL MEDICAL NETWORKS | {currentTime}
        </span>
      </div>

      <LiquidGlassCard className="max-w-4xl mx-auto w-full p-8 sm:p-12 bg-white bg-opacity-5 backdrop-filter backdrop-blur-lg border border-gray-700 border-opacity-30 shadow-2xl rounded-2xl animate-in zoom-in-95 duration-700">
        <div className="text-center space-y-6 flex flex-col items-center">
          <h1 className="text-4xl sm:text-5xl md:text-6xl lg:text-7xl font-black text-gray-50 leading-tight tracking-tight">
            Enterprise-Grade <span className="text-transparent bg-clip-text bg-gradient-to-r from-emerald-400 to-teal-300">Medical</span> Planning
          </h1>
          <p className="text-lg sm:text-xl text-gray-400 max-w-2xl font-light leading-relaxed">
            A strictly validated, zero-hallucination agentic architecture. We secure your medical journey with precise data, not assumptions.
          </p>
          <div className="pt-8">
            <Link href={isAuthenticated ? "/plan" : "/register"} passHref>
              <LiquidGlassButton className="px-12 py-4 text-lg sm:text-xl font-bold border-emerald-500/50 hover:bg-emerald-600/20 text-emerald-300 hover:text-white transition-all shadow-[0_0_30px_rgba(16,185,129,0.15)] hover:shadow-[0_0_40px_rgba(16,185,129,0.3)]">
                {isAuthenticated ? "Access Architect Console" : "Initialize Secure Session"}
              </LiquidGlassButton>
            </Link>
          </div>
        </div>
      </LiquidGlassCard>

      <div className="mt-20 sm:mt-24 max-w-6xl w-full grid grid-cols-1 sm:grid-cols-3 gap-6 sm:gap-8 px-4 animate-in fade-in slide-in-from-bottom-8 duration-1000 delay-300">
        <LiquidGlassCard className="p-8 hover:border-emerald-500/40 transition-all group">
          <div className="text-center space-y-4 flex flex-col items-center">
            <div className="p-4 bg-emerald-500/10 rounded-2xl group-hover:bg-emerald-500/20 transition-colors">
              <ServerStackIcon className="h-10 w-10 text-emerald-400" />
            </div>
            <h3 className="text-xl font-bold text-gray-100">Zero-Hallucination Engine</h3>
            <p className="text-gray-400 text-sm leading-relaxed">Strict schema enforcement ensures every hospital, flight, and price is backed by verifiable data sources.</p>
          </div>
        </LiquidGlassCard>

        <LiquidGlassCard className="p-8 hover:border-blue-500/40 transition-all group">
          <div className="text-center space-y-4 flex flex-col items-center">
            <div className="p-4 bg-blue-500/10 rounded-2xl group-hover:bg-blue-500/20 transition-colors">
              <GlobeAltIcon className="h-10 w-10 text-blue-400" />
            </div>
            <h3 className="text-xl font-bold text-gray-100">End-to-End Precision</h3>
            <p className="text-gray-400 text-sm leading-relaxed">From medical triage to aviation logistics and local accessibility, everything is cross-verified for fail-safe execution.</p>
          </div>
        </LiquidGlassCard>

        <LiquidGlassCard className="p-8 hover:border-amber-500/40 transition-all group">
          <div className="text-center space-y-4 flex flex-col items-center">
            <div className="p-4 bg-amber-500/10 rounded-2xl group-hover:bg-amber-500/20 transition-colors">
              <ShieldCheckIcon className="h-10 w-10 text-amber-400" />
            </div>
            <h3 className="text-xl font-bold text-gray-100">Safety & Compliance First</h3>
            <p className="text-gray-400 text-sm leading-relaxed">Built-in financial circuit breakers and Fly-Safe post-op recovery rules protect your health and your budget.</p>
          </div>
        </LiquidGlassCard>
      </div>
    </section>
  );
};

export default Home;