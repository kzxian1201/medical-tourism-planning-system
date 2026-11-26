// frontend/pages/index.tsx
import React, { useContext } from 'react';
import Link from 'next/link';
import LiquidGlassButton from '../components/ui/LiquidGlassButton';
import LiquidGlassCard from '../components/ui/LiquidGlassCard';
import { SessionContext } from '../contexts/SessionContext';
import { ShieldCheckIcon, GlobeAltIcon, ServerStackIcon } from '@heroicons/react/24/solid';

const Home: React.FC = () => {
  const { userId, authReady } = useContext(SessionContext) as any;
  const isAuthenticated = authReady && userId;

  return (
    <section className="flex-grow flex flex-col items-center justify-center text-center px-4 py-16 sm:py-20 md:py-28 lg:py-32 w-full">
      
      {/* Landing copy follows WS-07 (L-1..L-10): no live-network, accuracy,
          verification or safety claims the system cannot support. */}
      <div className="mb-8 flex items-center justify-center gap-3 bg-gray-900/60 border border-white/10 px-5 py-2 rounded-full backdrop-blur-md animate-in fade-in slide-in-from-top-4 duration-700">
        <span className="text-xs sm:text-sm font-mono text-gray-300 tracking-wider">
          GoWell MY · medical-trip planning assistant · prototype
        </span>
      </div>

      <LiquidGlassCard className="max-w-4xl mx-auto w-full p-8 sm:p-12 bg-white bg-opacity-5 backdrop-filter backdrop-blur-lg border border-gray-700 border-opacity-30 shadow-2xl rounded-2xl animate-in zoom-in-95 duration-700">
        <div className="text-center space-y-6 flex flex-col items-center">
          <h1 className="text-4xl sm:text-5xl md:text-6xl lg:text-7xl font-black text-gray-50 leading-tight tracking-tight">
            Plan a <span className="text-transparent bg-clip-text bg-gradient-to-r from-emerald-400 to-teal-300">medical trip</span> to Malaysia, step by step
          </h1>
          <p className="text-lg sm:text-xl text-gray-400 max-w-2xl font-light leading-relaxed">
            An AI planning assistant that suggests options for you to review and approve at each step. It does not book, pay, diagnose or give medical clearance; prices are indicative estimates, not quotes.
          </p>
          <div className="pt-8">
            <Link href={isAuthenticated ? "/plan" : "/register"} passHref>
              <LiquidGlassButton className="px-12 py-4 text-lg sm:text-xl font-bold border-emerald-500/50 hover:bg-emerald-600/20 text-emerald-300 hover:text-white transition-all shadow-[0_0_30px_rgba(16,185,129,0.15)] hover:shadow-[0_0_40px_rgba(16,185,129,0.3)]">
                {isAuthenticated ? "Open planner" : "Create an account"}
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
            <h3 className="text-xl font-bold text-gray-100">Reviewable options</h3>
            <p className="text-gray-400 text-sm leading-relaxed">Treatment options show whether a name is in the knowledge-base seed data or came from the planning assistant, and budget lines show where each amount came from. Demo items are labelled as synthetic. Nothing is labelled as verified.</p>
          </div>
        </LiquidGlassCard>

        <LiquidGlassCard className="p-8 hover:border-blue-500/40 transition-all group">
          <div className="text-center space-y-4 flex flex-col items-center">
            <div className="p-4 bg-blue-500/10 rounded-2xl group-hover:bg-blue-500/20 transition-colors">
              <GlobeAltIcon className="h-10 w-10 text-blue-400" />
            </div>
            <h3 className="text-xl font-bold text-gray-100">An AI check of your travel choices</h3>
            <p className="text-gray-400 text-sm leading-relaxed">An AI check compares your selected flight and hotel with your origin, departure date, budget, accessibility needs and preferred airlines. It is a model judgement, not a safety verification. Medical options and logistics are not checked by it.</p>
          </div>
        </LiquidGlassCard>

        <LiquidGlassCard className="p-8 hover:border-amber-500/40 transition-all group">
          <div className="text-center space-y-4 flex flex-col items-center">
            <div className="p-4 bg-amber-500/10 rounded-2xl group-hover:bg-amber-500/20 transition-colors">
              <ShieldCheckIcon className="h-10 w-10 text-amber-400" />
            </div>
            <h3 className="text-xl font-bold text-gray-100">Budget and recovery-date checks</h3>
            <p className="text-gray-400 text-sm leading-relaxed">Planning pauses for your review when the first suggested treatment costs more than 20% above your budget, and your trip dates are compared with the recovery period. The recovery comparison is marked incomplete unless credible recovery information is available. These are planning aids, not medical advice.</p>
          </div>
        </LiquidGlassCard>
      </div>
    </section>
  );
};

export default Home;