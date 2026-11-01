// frontend/components/displays/PlanSummaryDisplay.tsx
import React from 'react';
import LiquidGlassCard from '../ui/LiquidGlassCard';
import LiquidGlassButton from '../ui/LiquidGlassButton';
import { InterruptData } from '../../types/agent';

interface PlanSummaryProps {
  content: {
    planning_type: InterruptData['planning_type'];
    payload: InterruptData;
  };
  onSelect: (decision: any) => void;
}

const PlanSummaryDisplay: React.FC<PlanSummaryProps> = ({ content, onSelect }) => {
  const { planning_type, payload } = content;
  
  const titleMap: Record<string, string> = {
    medical_plans: 'SELECT A MEDICAL FACILITY',
    travel_arrangements: 'SELECT A FLIGHT & HOTEL',
    travel_logistics: 'CONFIRM LOCAL LOGISTICS'
  };
  
  const redoTargetMap: Record<string, string> = {
    medical_plans: 'medical_dept',
    travel_arrangements: 'travel_dept',
    travel_logistics: 'logistics_dept'
  };

  const title = titleMap[planning_type] || 'AVAILABLE OPTIONS';
  const targetNode = redoTargetMap[planning_type];
  const cards = payload?.output || [];
  
  const isOutputEmpty = !cards || cards.length === 0 || (cards.length === 1 && Object.keys(cards[0]).length === 0);

  if (isOutputEmpty) {
    const isTravel = planning_type === 'travel_arrangements';
    const emptyTitle = isTravel ? 'CRITICAL TRAVEL DETAILS REQUIRED' : 'LOGISTICS PREFERENCES REQUIRED';
    const emptyIcon = isTravel ? '✈️' : '🚕';
    const emptyDesc = isTravel 
      ? <>I noticed your <span className="text-amber-400 font-semibold">Departure City</span> or <span className="text-amber-400 font-semibold">Travel Dates</span> are missing. Please provide them below (e.g., <span className="italic text-gray-300">&quot;Flying from London, June 10 to June 15&quot;</span>) to fetch live flight data.</>
      : <>To provide tailored transport and dining options, please specify any <span className="text-amber-400 font-semibold">Dietary Restrictions</span> or <span className="text-amber-400 font-semibold">Accessibility Needs</span> (e.g., <span className="italic text-gray-300">&quot;Wheelchair access, Halal diet&quot;</span>).</>;

    return (
      <div className="w-full mt-4 flex flex-col items-center justify-center p-8 bg-gradient-to-b from-gray-900/80 to-amber-950/20 backdrop-blur-md rounded-2xl border border-amber-500/30 shadow-2xl text-center animate-in fade-in zoom-in duration-500">
        <div className="w-12 h-12 rounded-full bg-amber-500/10 flex items-center justify-center text-amber-400 mb-4 animate-pulse border border-amber-500/20 text-2xl">
          {emptyIcon}
        </div>
        <h3 className="text-lg font-black text-gray-200 mb-2 tracking-wide uppercase">{emptyTitle}</h3>
        <p className="text-sm text-gray-400 max-w-md mb-6 leading-relaxed">
          {emptyDesc}
        </p>
        
        <button
          onClick={() => onSelect({ type: 'redo', target_node: targetNode })}
          className="text-xs text-gray-500 hover:text-amber-400 transition-colors underline"
        >
          Skip & force retry anyway
        </button>
      </div>
    );
  }
  
  return (
    <div className="w-full space-y-6 animate-in fade-in slide-in-from-bottom-6 duration-700 mt-2">
      
      <div className="flex flex-col md:flex-row items-center justify-between space-y-4 md:space-y-0 mb-4 bg-black/20 p-3 rounded-2xl border border-white/5">
        <h2 className="text-sm md:text-base font-black text-transparent bg-clip-text bg-gradient-to-r from-emerald-400 to-teal-200 tracking-[0.2em] md:pl-4">
          {title}
        </h2>
        <button
          onClick={() => onSelect({ type: 'redo', target_node: targetNode })}
          className="px-4 py-2 bg-gray-800/80 hover:bg-gray-700 text-xs font-bold text-gray-300 rounded-xl transition-colors border border-gray-600 shadow-inner flex items-center gap-2"
        >
          <span>🔄</span> Regenerate
        </button>
      </div>
      
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 pb-2">
        {cards.map((card: any, index: number) => {
          const displayName = card.name || card.clinic_name || card.airline || card.hotel_name || `Option ${index + 1}`;
          const backendId = card.id || card.clinic_name || card.airline || card.flight_number || card.hotel_name || index.toString();

          return (
            <LiquidGlassCard
              key={backendId}
              className="p-5 flex flex-col hover:border-emerald-400/60 hover:shadow-[0_0_20px_rgba(52,211,153,0.1)] transition-all duration-300 bg-gray-900/80 border border-white/10 h-full"
            >
              <div className="flex justify-between items-start gap-3 pb-3 border-b border-white/5 shrink-0">
                <h3 className="text-base font-bold text-gray-100 leading-tight">
                  {displayName}
                </h3>
                <span className="text-emerald-400 text-sm font-mono font-bold whitespace-nowrap bg-emerald-950/40 px-2 py-1 rounded border border-emerald-500/20 shadow-inner mt-[-2px]">
                  {card.cost_usd || card.estimated_cost_usd || card.total_cost || card.estimated_cost_per_transfer_usd || "N/A"}
                </span>
              </div>
              
              <div className="flex-1 flex flex-col pt-3 pb-4">
                <p className="text-[11px] font-semibold text-emerald-500/80 uppercase tracking-wider mb-2 shrink-0 flex items-center gap-1">
                  <span>📍</span> {card.location || card.clinic_location || card.city || card.origin_iata || "Details"}
                </p>
                <div className="text-sm text-gray-300 leading-relaxed">
                  {card.brief_description || card.notes || card.duration || "Specific details will be processed..."}
                </div>
              </div>
              
              <div className="shrink-0 mt-auto pt-2">
                <LiquidGlassButton
                  onClick={() => onSelect({ type: 'select', selected_id: backendId, display_name: displayName })}
                  className="w-full bg-emerald-600/20 hover:bg-gradient-to-r hover:from-emerald-600 hover:to-teal-600 border border-emerald-500/30 hover:border-emerald-400 text-emerald-300 hover:text-white font-bold py-2.5 transition-all"
                >
                  Select This Option
                </LiquidGlassButton>
              </div>
            </LiquidGlassCard>
          )
        })}
      </div>
    </div>
  );
};

export default PlanSummaryDisplay;