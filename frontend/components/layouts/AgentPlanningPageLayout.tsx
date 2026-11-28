// frontend/components/layouts/AgentPlanningPageLayout.tsx
import React from 'react';

interface AgentLayoutProps {
  children: React.ReactNode;
}

// Full-width container for the planning workspace; no fixed viewport height (UX-31).
const AgentPlanningPageLayout: React.FC<AgentLayoutProps> = ({ children }) => (
  <div className="mx-auto w-full max-w-[1360px] flex-grow px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
    {children}
  </div>
);

export default AgentPlanningPageLayout;
