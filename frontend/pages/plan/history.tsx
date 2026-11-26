// frontend/pages/plan/history.tsx
import React, { useEffect, useState, useContext } from 'react';
import { SessionContext } from '../../contexts/SessionContext';
import MainLayout from '../../components/layouts/MainLayout';
import LiquidGlassCard from '../../components/ui/LiquidGlassCard';
import LiquidGlassButton from '../../components/ui/LiquidGlassButton';
import LoadingSpinner from '../../components/ui/LoadingSpinner';
import { useRouter } from 'next/router';
import HistoricalPlanCard from '../../components/displays/HistoricalPlanCard';
import LiquidGlassModal from "../../components/ui/LiquidGlassModal";
import { SavedSession } from '../../types/agent';

const HISTORY_NOTICE =
  'Plan sessions you started on this account. Finished plans are not saved here or to your account, so a ' +
  'session shows only its first message, and it cannot be continued after the planning service restarts.';

interface MessageProps {
  message: string | null | undefined;
  type: 'error' | 'success' | undefined;
}

const MessageDisplay: React.FC<MessageProps> = ({ message, type }) => {
  if (!message) return null;
  const bgColor = type === 'error' ? 'bg-red-500/30' : 'bg-green-500/30';
  const textColor = type === 'error' ? 'text-red-300' : 'text-green-300';
  return (
    <div className={`p-4 rounded-lg shadow-md ${bgColor} ${textColor} text-center font-medium transition-all duration-300`}>
      {message}
    </div>
  );
};

const HistoryPage: React.FC = () => {
  const { userId, authReady, fetchUserPlans, loadPlan, deleteSession, startNewPlan } = useContext(SessionContext) as any;
  const router = useRouter();

  const [historicalPlans, setHistoricalPlans] = useState<SavedSession[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [message, setMessage] = useState<{ text: string; type: 'error' | 'success' } | null>(null);
  
  const [isModalOpen, setIsModalOpen] = useState<boolean>(false);
  const [planToDelete, setPlanToDelete] = useState<string | null>(null);

  useEffect(() => {
    const getPlans = async () => {
      if (authReady && userId) {
        try {
          setIsLoading(true);
          const plans = await fetchUserPlans(userId);
          setHistoricalPlans(plans || []);
        } catch (err) {
          console.error("Failed to load historical plans:", err);
          setMessage({ text: "Failed to load historical plans.", type: 'error' });
        } finally {
          setIsLoading(false);
        }
      }
    };
    getPlans();
  }, [authReady, userId, fetchUserPlans]);

  const handleLoadPlan = (plan: any) => {
    loadPlan(plan.id, userId);
    router.push('/plan');
  };

  const handleDeletePlan = (planId: string) => {
    setPlanToDelete(planId);
    setIsModalOpen(true);
  };

  const confirmDelete = async () => {
    if (!planToDelete) return;
    try {
      await deleteSession(planToDelete);
      setHistoricalPlans(prev => prev.filter(p => p.id !== planToDelete));
      setMessage({ text: "Plan successfully deleted.", type: 'success' });
    } catch (err) {
      console.error("Failed to delete the plan:", err);
      setMessage({ text: "Failed to delete the plan.", type: 'error' });
    } finally {
      setIsModalOpen(false);
      setPlanToDelete(null);
    }
  };

  const handleStartNewPlanClick = async () => {
    try {
      await startNewPlan();
    } catch {
      setMessage({ text: "Could not start a new plan. Please try again.", type: 'error' });
      return;
    }
    router.push('/plan');
  };

  if (!authReady || isLoading) {
    return (
      <MainLayout isAuthPage={false}>
        <div className="flex justify-center items-center w-full min-h-[50vh]">
          <LoadingSpinner messageType={authReady ? "profile-load" : "auth"} />
        </div>
      </MainLayout>
    );
  }

  return (
    <MainLayout isAuthPage={false}>
      <LiquidGlassCard className="max-w-7xl mx-auto p-8 space-y-8">
        <h2 className="text-3xl font-bold text-primary-light text-center">My Plan Sessions</h2>
        {/* WS-D: finished plans live only in the browser tab that made them (no Firestore
            write; durable persistence awaits Owner decision D-A0 / P7-OD-04). */}
        <p data-history-notice className="text-gray-300 text-center mb-8">{HISTORY_NOTICE}</p>

        <MessageDisplay message={message?.text} type={message?.type} />

        {historicalPlans.length === 0 ? (
          <div className="text-center space-y-4">
            <p className="text-gray-300">You don&apos;t have any past plans yet.</p>
            <LiquidGlassButton onClick={handleStartNewPlanClick}>Start Your First Plan</LiquidGlassButton>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {historicalPlans.map(plan => (
              <HistoricalPlanCard
                key={plan.id || Math.random().toString()}
                plan={plan}
                onLoad={handleLoadPlan}
                onDelete={handleDeletePlan}
              />
            ))}
          </div>
        )}

        {historicalPlans.length > 0 && (
          <div className="flex justify-center mt-8">
            <LiquidGlassButton onClick={handleStartNewPlanClick} className="bg-transparent border border-primary text-primary hover:bg-primary hover:text-white">
              Create New Plan
            </LiquidGlassButton>
          </div>
        )}

        <LiquidGlassModal
          isOpen={isModalOpen}
          onCancel={() => setIsModalOpen(false)}
          onConfirm={confirmDelete}
          title="Delete Plan"
          message="Are you sure you want to delete this plan? This action cannot be undone."
          variant="danger"
          confirmLabel="Delete"
        />
      </LiquidGlassCard>
    </MainLayout>
  );
};

export default HistoryPage;