//
// E-5B B1: application-wide disclosure of the planning service's mode, on every
// page. Driven only by the backend's /health, never by the data on screen, so it
// stays visible even if an item's own synthetic-data metadata is missing.
// Restyled for "Rain & Paper": only className values changed; role, data-service-mode,
// sticky placement and SERVICE_MODE_TEXT are contracts (E04 TC-12, TC-29).
// Phase 4 adds one effect that publishes the banner height (the view is unchanged).
import React, { useEffect, useState } from 'react';
import { fetchServiceMode, SERVICE_MODE_TEXT, type ServiceMode } from '../../lib/serviceMode';

const RECHECK_MS = 30_000;

// Pure view, rendered on the server and in tests.
export const ServiceModeBannerView: React.FC<{ mode: ServiceMode }> = ({ mode }) => {
  if (mode.state === 'live') return null;
  if (mode.state === 'demo') {
    return (
      <div role="status" data-service-mode="demo"
           className="sticky top-0 z-[60] w-full border-b border-gw-incomplete-fg/30 bg-gw-incomplete-bg px-4 py-2 text-center text-body-s font-semibold text-gw-incomplete-fg">
        {SERVICE_MODE_TEXT.demo}
        {mode.scenarioId && <span className="ml-2 font-normal">({mode.scenarioId})</span>}
      </div>
    );
  }
  return (
    <div role="status" data-service-mode={mode.state}
         className="sticky top-0 z-[60] w-full border-b border-gw-info-fg/20 bg-gw-info-bg px-4 py-1.5 text-center text-body-s text-gw-info-fg">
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

  // Phase 4: publish the banner's real height as --gw-top-stack, so overlays (the
  // concierge sheet and drawer) and scroll padding stop below it however it wraps.
  useEffect(() => {
    const root = document.documentElement;
    const el = document.querySelector<HTMLElement>('[data-service-mode]');
    if (!el) {
      root.style.setProperty('--gw-top-stack', '0px');
      return undefined;
    }
    const publish = () => root.style.setProperty('--gw-top-stack', `${Math.ceil(el.getBoundingClientRect().height)}px`);
    publish();
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(publish) : null;
    ro?.observe(el);
    return () => ro?.disconnect();
  }, [mode]);

  return <ServiceModeBannerView mode={mode} />;
};

export default ServiceModeBanner;
