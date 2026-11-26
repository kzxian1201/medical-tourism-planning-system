// frontend/pages/plan/index.tsx
import React, { useState, useContext } from 'react';
import AgentPlanningPageLayout from '../../components/layouts/AgentPlanningPageLayout';
import ChatHistory from '../../components/displays/ChatHistory';
import LiquidGlassButton from '../../components/ui/LiquidGlassButton';
import FinalizedPlanDisplay from '../../components/displays/FinalizedPlanDisplay';
import { SessionContext } from '../../contexts/SessionContext';
import { useMedicalAgent } from '../../hooks/useMedicalAgent';
import { PLANNING_DISCLAIMER } from '../../lib/planView';

const PlanPage: React.FC = () => {
  const { sessionState, startNewPlan, planError } = useContext(SessionContext) as any;
  const backendUrl = process.env.NEXT_PUBLIC_BACKEND_BASE_URL || 'http://127.0.0.1:8000';

  const {
    messages, sendMessage, isLoading, streamingContent, agentStatus, interruptData,
    needsNewPlan, setNeedsNewPlan, interruptedStep
  } = useMedicalAgent(backendUrl);

  const [inputVal, setInputVal] = useState<string>('');

  const handleDecision = async (decision: any) => {
    await sendMessage(JSON.stringify(decision), sessionState, true);
  };

  const isMissingInfo = interruptData && (!interruptData.output || interruptData.output.length === 0);
  const targetNode = interruptData?.planning_type === 'travel_arrangements' ? 'travel_dept' : 'logistics_dept';

  let dynamicPlaceholder = "Type your medical request...";
  if (isMissingInfo) {
    dynamicPlaceholder = targetNode === 'travel_dept'
      ? "e.g., Flying from Beijing, June 10 to June 15..."
      : "e.g., Need wheelchair access, strict Halal diet...";
  }

  const handleSubmit = async (e: React.SyntheticEvent) => {
    e.preventDefault();
    if (!inputVal.trim() || isLoading) return;
    const currentInput = inputVal;
    setInputVal('');

    if (isMissingInfo) {
      const redoPayload = {
        type: 'redo',
        target_node: targetNode,
        supplemental_input: currentInput
      };
      await sendMessage(JSON.stringify(redoPayload), sessionState, true);
      return;
    }

    await sendMessage(currentInput, sessionState, false);
  };

  const handleNewPlan = async () => {
    try {
      await startNewPlan();
      setNeedsNewPlan(false);
    } catch {
      // Shown through planError.
    }
  };

  // interruptedStep: a run that stopped inside a step (NF-25) is run again unchanged.
  const isInputDisabled = isLoading || needsNewPlan || !!interruptedStep || !sessionState?.sessionId
    || (!!interruptData && !isMissingInfo);

  if (sessionState?.final_report) {
    return (
      <AgentPlanningPageLayout>
        <div className="w-full max-w-5xl h-[85vh] overflow-y-auto custom-scrollbar pb-10 fade-in zoom-in duration-500">
          <FinalizedPlanDisplay
            plan={sessionState.final_report}
            onReset={handleNewPlan}
          />
        </div>
      </AgentPlanningPageLayout>
    );
  }

  return (
    <AgentPlanningPageLayout>
      <div className="w-full max-w-4xl h-[85vh] flex flex-col bg-gray-900/50 rounded-3xl border border-white/10 shadow-2xl relative overflow-hidden">
        
        <div className="absolute top-0 left-0 w-full h-[1px] bg-gradient-to-r from-transparent via-emerald-500/50 to-transparent"></div>

        <div className="flex-1 min-h-0 overflow-hidden bg-black/20 backdrop-blur-md flex flex-col">
          <ChatHistory
            messages={messages}
            streamingContent={streamingContent}
            isLoading={isLoading}
            agentStatus={agentStatus}
            interruptData={interruptData}
            onDecision={handleDecision}
          />
        </div>

        {(needsNewPlan || planError) && (
          <div role="alert" className="px-4 pt-3 flex items-center justify-between gap-4 text-sm text-amber-200">
            <span>{planError || 'This plan can no longer be continued.'}</span>
            <LiquidGlassButton type="button" onClick={handleNewPlan} className="px-4">
              {needsNewPlan ? 'Start a new plan' : 'Try again'}
            </LiquidGlassButton>
          </div>
        )}
        {interruptedStep && !isLoading && (
          <div className="px-4 pt-3 flex justify-end">
            <LiquidGlassButton
              type="button"
              onClick={() => handleDecision({ type: 'redo', target_node: interruptedStep })}
              className="px-4"
            >
              Run this step again
            </LiquidGlassButton>
          </div>
        )}
        <div className="p-4 bg-gray-900/80 backdrop-blur-xl border-t border-white/5 rounded-b-3xl mb-4 shadow-[0_-10px_30px_rgba(0,0,0,0.5)]">
          <p data-plan-disclaimer className="mb-3 text-[11px] text-gray-400">{PLANNING_DISCLAIMER}</p>
          <form onSubmit={handleSubmit} className="flex gap-4">
            <input
              type="text"
              value={inputVal}
              onChange={(e) => setInputVal(e.target.value)}
              placeholder={dynamicPlaceholder}
              className="flex-1 bg-black/40 border border-white/10 rounded-xl px-5 py-3 text-white placeholder-gray-500 focus:outline-none focus:border-emerald-500/50 focus:ring-1 focus:ring-emerald-500/50 transition-all disabled:opacity-40 text-sm font-light tracking-wide"
              disabled={isInputDisabled}
            />
            <LiquidGlassButton
              type="submit"
              disabled={isInputDisabled || !inputVal.trim()}
              className="px-8 bg-emerald-600/80 hover:bg-emerald-500/80 border-emerald-400/30 text-white font-bold tracking-wide"
            >
              TRANSMIT
            </LiquidGlassButton>
          </form>
        </div>

      </div>
    </AgentPlanningPageLayout>
  );
};

export default PlanPage;