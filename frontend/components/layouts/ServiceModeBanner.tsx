// frontend/components/layouts/ServiceModeBanner.tsx
//
// E-5B B1: application-wide disclosure of the planning service's mode, on every
// page. Driven only by the backend's /health, never by the data on screen, so it
// stays visible even if an item's own synthetic-data metadata is missing.
import React, { useEffect, useState } from 'react';
import { fetchServiceMode, SERVICE_MODE_TEXT, type ServiceMode } from '../../lib/serviceMode';

const RECHECK_MS = 30_000;

// Pure view, rendered on the server and in tests.
export const ServiceModeBannerView: React.FC<{ mode: ServiceMode }> = ({ mode }) => {
  if (mode.state === 'live') return null;
  if (mode.state === 'demo') {
    return (
      <div role="status" data-service-mode="demo"
           className="sticky top-0 z-[60] w-full bg-amber-500 text-black text-center text-xs md:text-sm font-bold px-4 py-2 shadow-lg">
        {SERVICE_MODE_TEXT.demo}
        {mode.scenarioId && <span className="font-mono font-normal ml-2">({mode.scenarioId})</span>}
      </div>
    );
  }
  return (
    <div role="status" data-service-mode={mode.state}
         className="sticky top-0 z-[60] w-full bg-gray-800 text-gray-200 text-center text-xs px-4 py-1.5 border-b border-white/10">
      {SERVICE_MODE_TEXT[mode.state]}
    </div>
  );
};

const ServiceModeBanner: React.FC<{ backendUrl: string }> = ({ backendUrl }) => {
  const [mode, setMode] = useState<ServiceMode>({ state: 'checking' });

  useEffect(() => {
    let active = true;
    const check = () => fetchServiceMode(backendUrl).then((m) => { if (active) setMode(m); });
    check();
    // The backend can restart in another mode: check again regularly and on focus.
    const timer = setInterval(check, RECHECK_MS);
    window.addEventListener('focus', check);
    return () => {
      active = false;
      clearInterval(timer);
      window.removeEventListener('focus', check);
    };
  }, [backendUrl]);

  return <ServiceModeBannerView mode={mode} />;
};

export default ServiceModeBanner;
