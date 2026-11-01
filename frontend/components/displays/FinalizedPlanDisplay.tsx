// frontend/components/displays/FinalizedPlanDisplay.tsx
import React from 'react';
import LiquidGlassButton from '../ui/LiquidGlassButton';
import { FinalProposalData } from '../../types/agent';

interface FinalizedPlanProps {
  plan: FinalProposalData;
  onReset: () => void;
  onAddToFavorites?: () => void;
  onEditPlan?: () => void;
}

const FinalizedPlanDisplay: React.FC<FinalizedPlanProps> = ({ plan, onReset, onAddToFavorites, onEditPlan }) => {
  const renderArray = (arr?: string[]) => (!arr || arr.length === 0 ? 'Not specified' : arr.join(', '));
  const med = plan.itinerary_details?.medical;
  const flight = plan.itinerary_details?.flights;
  const acc = plan.itinerary_details?.accommodations;
  const log = plan.localLogistics;

  return (
    <div className="max-w-5xl mx-auto p-4 md:p-8 animate-in fade-in zoom-in-95 duration-700">
      
      <div className="flex flex-col md:flex-row justify-between items-center bg-gray-900/80 backdrop-blur-2xl p-8 rounded-3xl border border-white/10 shadow-2xl mb-6 relative overflow-hidden">
        <div className="absolute top-0 right-0 w-64 h-64 bg-emerald-500/10 rounded-full blur-[80px] -mr-20 -mt-20"></div>
        <div className="z-10 text-center md:text-left mb-6 md:mb-0">
          <h2 className="text-3xl md:text-4xl font-black text-transparent bg-clip-text bg-gradient-to-r from-emerald-400 to-teal-200 mb-2 tracking-tight">
            {plan.document_title || "Your MediJourney Plan"}
          </h2>
          <p className="text-emerald-500/80 text-sm uppercase tracking-widest font-bold flex items-center justify-center md:justify-start gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
            Status: {plan.status.replace('_', ' ')}
          </p>
        </div>
        <div className="z-10 bg-black/40 px-8 py-5 rounded-2xl border border-white/5 shadow-inner text-center backdrop-blur-md">
          <h3 className="text-xs uppercase tracking-widest text-gray-500 mb-1">Total Estimated Budget</h3>
          <p className="text-4xl font-mono font-black text-white">
            <span className="text-emerald-500 mr-1">$</span>
            {plan.total_estimated_budget_usd?.toLocaleString() || '0'}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-12 gap-6">
        
        <div className="md:col-span-7 bg-gray-900/60 backdrop-blur-xl p-6 md:p-8 rounded-3xl border border-blue-500/20 shadow-lg relative group hover:border-blue-500/40 transition-all">
          <div className="absolute top-0 right-0 w-32 h-32 bg-blue-500/10 rounded-full blur-[50px] transition-all group-hover:bg-blue-500/20"></div>
          <div className="flex items-center gap-3 mb-6 border-b border-white/5 pb-4">
            <div className="p-2.5 bg-blue-500/20 rounded-xl text-blue-400">🏥</div>
            <h3 className="text-xl font-bold text-gray-100">Medical Procedure</h3>
          </div>
          <div className="space-y-5">
            <div>
              <p className="text-xs text-gray-500 uppercase tracking-wider mb-1">Facility</p>
              <p className="text-lg font-semibold text-white">{med?.hospital_name || 'N/A'}</p>
            </div>
            <div>
              <p className="text-xs text-gray-500 uppercase tracking-wider mb-1">Treatment</p>
              <p className="text-base text-gray-200">{med?.procedure_name || 'N/A'}</p>
            </div>
            <div className="grid grid-cols-2 gap-4 bg-black/20 p-4 rounded-2xl border border-white/5">
              <div>
                <p className="text-[10px] text-gray-500 uppercase tracking-wider">Surgery Date</p>
                <p className="text-sm font-mono text-blue-300 mt-1">{med?.surgery_date || 'TBD'}</p>
              </div>
              <div>
                <p className="text-[10px] text-gray-500 uppercase tracking-wider">Recovery</p>
                <p className="text-sm text-emerald-400 mt-1">{med?.recovery_period || 'N/A'}</p>
              </div>
            </div>
          </div>
        </div>

        <div className="md:col-span-5 bg-gray-900/60 backdrop-blur-xl p-6 rounded-3xl border border-amber-500/20 shadow-lg flex flex-col group hover:border-amber-500/40 transition-all">
          <div className="flex items-center gap-3 mb-4 border-b border-white/5 pb-4 shrink-0">
            <div className="p-2 bg-amber-500/20 rounded-xl text-amber-400">🏨</div>
            <h3 className="text-lg font-bold text-gray-100">Accommodation</h3>
          </div>
          {acc ? (
            <div className="space-y-3 flex-1">
              <p className="font-bold text-white text-base">{acc.hotel_name}</p>
              <p className="text-xs text-gray-400">{acc.location}</p>
              <p className="text-xs px-2 py-1 bg-amber-500/10 text-amber-300 inline-block rounded border border-amber-500/20">{acc.room_type}</p>
              <div className="flex justify-between items-center mt-auto pt-4 border-t border-white/5">
                <div className="text-left">
                  <p className="text-[10px] text-gray-500 uppercase">Check-in</p>
                  <p className="text-xs text-white font-mono mt-0.5">{acc.check_in_date || 'TBD'}</p>
                </div>
                <div className="text-right">
                  <p className="text-[10px] text-gray-500 uppercase">Check-out</p>
                  <p className="text-xs text-white font-mono mt-0.5">{acc.check_out_date || 'TBD'}</p>
                </div>
              </div>
            </div>
          ) : (
            <div className="flex-1 flex flex-col items-center justify-center text-center opacity-40">
              <p className="text-sm text-gray-400">No hotel reserved.</p>
            </div>
          )}
        </div>

        <div className="md:col-span-6 bg-gray-900/60 backdrop-blur-xl p-6 rounded-3xl border border-purple-500/20 shadow-lg flex flex-col group hover:border-purple-500/40 transition-all">
          <div className="flex items-center gap-3 mb-5 border-b border-white/5 pb-4 shrink-0">
            <div className="p-2 bg-purple-500/20 rounded-xl text-purple-400">✈️</div>
            <h3 className="text-lg font-bold text-gray-100">Flight Details</h3>
          </div>
          {flight ? (
            <div className="flex-1 flex flex-col justify-center space-y-4">
              <div className="flex justify-between items-center">
                <p className="font-bold text-white text-lg">{flight.airline}</p>
                <p className="text-xs text-gray-400 font-mono bg-black/30 px-3 py-1.5 rounded-lg border border-white/5">{flight.flight_number}</p>
              </div>
              <div className="flex items-center justify-between bg-black/20 p-4 rounded-2xl border border-white/5 relative">
                <div className="text-center z-10 bg-black/40 px-4 py-3 rounded-xl backdrop-blur-md shadow-lg">
                  <p className="text-2xl font-black font-mono text-white">{flight.origin_iata}</p>
                  <p className="text-xs text-gray-400 mt-1">{flight.departure_time || 'TBD'}</p>
                </div>
                <div className="flex-1 border-t-2 border-dashed border-purple-500/30 mx-4 relative">
                  <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 text-purple-400 bg-gray-900 px-2 rounded-full">✈</div>
                </div>
                <div className="text-center z-10 bg-black/40 px-4 py-3 rounded-xl backdrop-blur-md shadow-lg">
                  <p className="text-2xl font-black font-mono text-white">{flight.destination_iata}</p>
                  <p className="text-xs text-gray-400 mt-1">{flight.arrival_time || 'TBD'}</p>
                </div>
              </div>
            </div>
          ) : (
            <div className="flex-1 flex flex-col items-center justify-center border-2 border-dashed border-white/5 rounded-2xl p-6 opacity-50">
              <span className="text-3xl mb-2 grayscale">🛬</span>
              <p className="text-sm text-gray-400">Flight pending arrangement</p>
            </div>
          )}
        </div>

        <div className="md:col-span-6 bg-gray-900/60 backdrop-blur-xl p-6 rounded-3xl border border-emerald-500/20 shadow-lg group hover:border-emerald-500/40 transition-all">
          <div className="flex items-center gap-3 mb-5 border-b border-white/5 pb-4">
            <div className="p-2 bg-emerald-500/20 rounded-xl text-emerald-400">🚕</div>
            <h3 className="text-lg font-bold text-gray-100">Local Logistics</h3>
          </div>
          <div className="grid grid-cols-2 gap-y-4 gap-x-2 text-sm">
            <div>
              <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">Airport Pickup</p>
              <p className="text-gray-200">{log?.airportPickupService === 'yes' ? '✅ Scheduled' : '❌ Self-arranged'}</p>
            </div>
            <div>
              <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">SIM Card</p>
              <p className="text-gray-200">{log?.localSimCardAssistance === 'yes' ? '✅ Arranged' : '❌ Not needed'}</p>
            </div>
            <div className="col-span-2">
              <p className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">Dietary Needs</p>
              <p className="text-gray-300 bg-black/20 p-2 rounded-lg border border-white/5">{renderArray(log?.specificDietaryPreferences)}</p>
            </div>
          </div>
        </div>

      </div>

      <div className="mt-6 flex flex-col md:flex-row gap-6">
        <div className="flex-1 bg-gradient-to-br from-gray-900/80 to-black/60 backdrop-blur-xl p-6 rounded-3xl border border-white/10 shadow-lg">
          <h4 className="text-emerald-400 font-bold mb-4 flex items-center gap-2">
            <span>📋</span> Recommended Next Steps
          </h4>
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm text-gray-300">
            {plan.next_steps?.map((step) => (
              <li key={step} className="flex items-start gap-2 bg-white/5 p-3 rounded-xl border border-white/5">
                <span className="text-emerald-500 font-bold">{plan.next_steps.indexOf(step) + 1}.</span> {step}
              </li>
            ))}
          </ul>
        </div>
        
        <div className="md:w-1/3 flex flex-col justify-between gap-4">
          <div className="bg-red-950/20 p-4 rounded-3xl border border-red-500/20 text-center flex-1 flex items-center justify-center">
            <p className="text-[11px] text-red-300/80 leading-relaxed italic px-2">
              {plan.disclaimer}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <LiquidGlassButton onClick={onReset} className="w-full text-xs py-3 bg-gray-700/50 hover:bg-gray-600/50">
              New Plan
            </LiquidGlassButton>
            {onAddToFavorites && (
              <LiquidGlassButton onClick={onAddToFavorites} className="w-full text-xs py-3 bg-emerald-600/80 hover:bg-emerald-500/80 text-white border-emerald-400/30">
                Save Plan
              </LiquidGlassButton>
            )}
          </div>
        </div>
      </div>

    </div>
  );
};

export default FinalizedPlanDisplay;