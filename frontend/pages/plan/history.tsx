// frontend/pages/plan/history.tsx
// "Plan sessions". Rendered once inside the MainLayout applied by _app (UX-01: the
// page-level MainLayout wrapper was removed).
import React, { useEffect, useState, useContext } from 'react';
import Link from 'next/link';
import { SessionContext } from '../../contexts/SessionContext';
import Button, { buttonClasses } from '../../components/ui/Button';
import LoadingSpinner from '../../components/ui/LoadingSpinner';
import { useRouter } from 'next/router';
import HistoricalPlanCard from '../../components/displays/HistoricalPlanCard';
import Dialog from '../../components/ui/Dialog';
import { Notice, EmptyState } from '../../components/ui/Notice';
import { SavedSession } from '../../types/agent';

const HISTORY_NOTICE =
  'These are the planning sessions started on this account. Finished plans are not saved here or to your account, ' +
  "so each session shows only its first message. A session can't be continued after the planning service restarts.";

// Groups sessions by the day they started (en-MY dates); sessions without a date go last.
const dayLabel = (plan: SavedSession) =>
  plan.timestamp?.toDate
    ? plan.timestamp.toDate().toLocaleDateString('en-MY', { day: 'numeric', month: 'long', year: 'numeric' })
    : 'Date not recorded';

const HistoryPage: React.FC = () => {
  const { userId, authReady, fetchUserPlans, loadPlan, deleteSession, startNewPlan } = useContext(SessionContext) as any;
  const router = useRouter();

  const [historicalPlans, setHistoricalPlans] = useState<SavedSession[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [message, setMessage] = useState<{ text: string; type: 'error' | 'success' } | null>(null);
  const [isModalOpen, setIsModalOpen] = useState<boolean>(false);
  const [planToDelete, setPlanToDelete] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<boolean>(false);

  useEffect(() => {
    const getPlans = async () => {
      if (authReady && userId) {
        try {
          setIsLoading(true);
          const plans = await fetchUserPlans(userId);
          setHistoricalPlans(plans || []);
        } catch (err) {
          console.error("Failed to load historical plans:", err);
          setMessage({ text: "We couldn't load your sessions. Refresh the page to try again.", type: 'error' });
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
    setDeleting(true);
    try {
      await deleteSession(planToDelete);
      setHistoricalPlans(prev => prev.filter(p => p.id !== planToDelete));
      setMessage({ text: "Session deleted.", type: 'success' });
    } catch (err) {
      console.error("Failed to delete the plan:", err);
      setMessage({ text: "We couldn't delete that session. Please try again.", type: 'error' });
    } finally {
      setDeleting(false);
      setIsModalOpen(false);
      setPlanToDelete(null);
    }
  };

  const handleStartNewPlanClick = async () => {
    try {
      await startNewPlan();
    } catch {
      setMessage({ text: "We couldn't start a new plan. Please try again.", type: 'error' });
      return;
    }
    router.push('/plan');
  };

  if (authReady && !userId) {
    return (
      <div className="mx-auto w-full max-w-[960px] px-4 py-12 sm:px-6 lg:px-8">
        <EmptyState
          headingLevel="h1"
          title="Log in to see your planning history"
          action={<Link href="/login" className={buttonClasses('primary')}>Log in</Link>}
        >
          Sessions are listed under the account that started them.
        </EmptyState>
      </div>
    );
  }

  if (!authReady || isLoading) {
    return (
      <div className="flex min-h-[50vh] w-full items-center justify-center">
        <LoadingSpinner messageType={authReady ? "profile-load" : "auth"} />
      </div>
    );
  }

  const groups = historicalPlans.reduce<Array<{ day: string; plans: SavedSession[] }>>((acc, plan) => {
    const day = dayLabel(plan);
    const group = acc.find((g) => g.day === day);
    if (group) group.plans.push(plan); else acc.push({ day, plans: [plan] });
    return acc;
  }, []);

  return (
    <div className="mx-auto w-full max-w-[960px] px-4 py-8 sm:px-6 lg:px-8 lg:py-12">
      <h1 className="font-display text-display-l font-medium text-gw-ink">Your planning history</h1>
      {/* WS-D: finished plans live only in the browser tab that made them (no Firestore
          write; durable persistence awaits Owner decision D-A0 / P7-OD-04). */}
      <Notice tone="info" className="mt-6"><p data-history-notice>{HISTORY_NOTICE}</p></Notice>

      {message && (
        <Notice tone={message.type === 'error' ? 'block' : 'pass'} role={message.type === 'error' ? 'alert' : 'status'} className="mt-4">
          {message.text}
        </Notice>
      )}

      {historicalPlans.length === 0 ? (
        <EmptyState title="No planning sessions yet" className="mt-8"
                    action={<Button onClick={handleStartNewPlanClick}>Start Your First Plan</Button>}>
          When you start a plan, it&apos;ll be listed here.
        </EmptyState>
      ) : (
        <div className="mt-8 space-y-8">
          {groups.map((group) => (
            <section key={group.day} aria-label={group.day}>
              <h2 className="mb-3 text-body-s font-semibold text-gw-ink-soft">{group.day}</h2>
              <ul className="gw-stagger divide-y divide-gw-stone/70 overflow-hidden rounded-surface border border-gw-stone/80 bg-gw-rice shadow-elev-1">
                {group.plans.map((plan, i) => (
                  <li key={plan.id || Math.random().toString()} style={{ '--i': i } as React.CSSProperties}>
                    <HistoricalPlanCard plan={plan} onLoad={handleLoadPlan} onDelete={handleDeletePlan} />
                  </li>
                ))}
              </ul>
            </section>
          ))}
          <div className="flex justify-center pt-2">
            <Button variant="secondary" onClick={handleStartNewPlanClick}>Create New Plan</Button>
          </div>
        </div>
      )}

      <Dialog
        isOpen={isModalOpen}
        tone="danger"
        pending={deleting}
        onCancel={() => setIsModalOpen(false)}
        onConfirm={confirmDelete}
        title="Delete this session?"
        message="It will be removed from your account. You can't undo this."
        confirmLabel="Delete"
      />
    </div>
  );
};

export default HistoryPage;
