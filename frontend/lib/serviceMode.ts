// frontend/lib/serviceMode.ts
//
// E-5B B1: the planning service's actual mode, read from the backend's /health.
// Only an explicit, ready answer counts: demo_mode === true is demo, false is live.
// Anything else (unreachable, still starting, malformed, a missing field) is
// "unknown" and is shown as such: it is never taken to mean live.

export type ServiceMode =
  | { state: 'checking' }
  | { state: 'demo'; scenarioId: string | null }
  | { state: 'live' }
  | { state: 'unknown' };

export const SERVICE_MODE_TEXT = {
  checking: 'Checking the planning service mode…',
  demo: 'DEMO MODE · synthetic data · nothing here is a real hospital, price, booking or availability',
  unknown: 'Service mode unknown · the planning service could not be confirmed as demo or live',
} as const;

export function parseHealth(body: unknown): ServiceMode {
  if (typeof body !== 'object' || body === null) return { state: 'unknown' };
  const b = body as Record<string, unknown>;
  if (b.status !== 'ok') return { state: 'unknown' };
  if (b.demo_mode === true) {
    return { state: 'demo', scenarioId: typeof b.scenario_id === 'string' && b.scenario_id ? b.scenario_id : null };
  }
  if (b.demo_mode === false) return { state: 'live' };
  return { state: 'unknown' };
}

export async function fetchServiceMode(
  backendUrl: string,
  fetchImpl: typeof fetch = fetch,
  timeoutMs = 5000,
): Promise<ServiceMode> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetchImpl(`${backendUrl.replace(/\/+$/, '')}/health`, { signal: controller.signal });
    if (!response.ok) return { state: 'unknown' };
    return parseHealth(await response.json());
  } catch {
    return { state: 'unknown' };
  } finally {
    clearTimeout(timer);
  }
}
