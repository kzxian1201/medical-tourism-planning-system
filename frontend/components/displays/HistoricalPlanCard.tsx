// frontend/components/displays/HistoricalPlanCard.tsx
import React from 'react';
import LiquidGlassCard from '../ui/LiquidGlassCard';
import LiquidGlassButton from '../ui/LiquidGlassButton';
import { SavedSession } from '../../types/agent';
import { toPlanView } from '../../lib/planView';

interface HistoricalPlanProps {
  plan: SavedSession;
  onLoad: (plan: SavedSession) => void;
  onDelete?: (planId: string) => void;
}

const HistoricalPlanCard: React.FC<HistoricalPlanProps> = ({ plan, onLoad, onDelete }) => {
  // The plan itself sits under final_report on the saved session document.
  const view = toPlanView(plan.final_report);
  const purpose = view?.medical?.treatment || 'Medical Consultation';
  const destination = view?.medical?.facility || 'N/A';
  // Finished plans are never written to the session document (kept in the tab only),
  // so a card without one says so instead of implying a stored plan.
  const status = view?.statusLabel || 'Finished plan not saved';
  const timestamp = plan.timestamp?.toDate
    ? plan.timestamp.toDate().toLocaleDateString()
    : 'Date not recorded';

  return (
    <LiquidGlassCard className="p-6 space-y-4 flex flex-col justify-between hover:scale-[1.02] transition-transform duration-300 border-white/5">
      <div>
        <div className="flex justify-between items-start mb-2">
          <h3 className="text-xl font-bold text-emerald-400">
            Plan ID: {plan.id?.substring(0, 8).toUpperCase() || 'NEW'}
          </h3>
          <span className="text-[10px] text-gray-500 font-mono">{timestamp}</span>
        </div>
        
        <div className="space-y-2 text-sm text-gray-300">
          <p><span className="font-semibold text-gray-500">Procedure:</span> {purpose}</p>
          <p><span className="font-semibold text-gray-500">Facility:</span> {destination}</p>
          <p><span className="font-semibold text-gray-500">Status:</span> {status}</p>
        </div>
      </div>
      
      <LiquidGlassButton
        onClick={() => onLoad(plan)}
        className="w-full mt-4 text-xs py-2 bg-emerald-600/20 hover:bg-emerald-600/40 text-emerald-300 border border-emerald-500/30"
      >
        Open session
      </LiquidGlassButton>
    </LiquidGlassCard>
  );
};

export default HistoricalPlanCard;