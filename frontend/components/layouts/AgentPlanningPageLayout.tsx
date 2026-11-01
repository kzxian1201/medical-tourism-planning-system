// frontend/components/layouts/AgentPlanningPageLayout.tsx
import React from 'react';

interface AgentLayoutProps {
  children: React.ReactNode;
}

const AgentPlanningPageLayout: React.FC<AgentLayoutProps> = ({ children }) => {
  return (
    <div className="flex-grow flex items-center justify-center w-full min-h-[calc(100vh-160px)] p-4 md:p-6 lg:p-8 overflow-hidden">
      {children}
    </div>
  );
};

export default AgentPlanningPageLayout;