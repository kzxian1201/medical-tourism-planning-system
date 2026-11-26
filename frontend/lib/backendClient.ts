// frontend/lib/backendClient.ts
// Every call to the planning backend goes through here, so every call carries the
// signed-in user's ID token. Tokens are only held in memory for one request: never
// stored, logged or put in a URL.

/** Returns the current user's ID token, or null when nobody is signed in. */
export type TokenSource = (forceRefresh: boolean) => Promise<string | null>;

export class BackendError extends Error {
  /** HTTP status; 0 when the backend could not be reached. */
  readonly status: number;

  constructor(status: number) {
    super(`Backend request failed (${status})`);
    this.name = 'BackendError';
    this.status = status;
  }
}

const MESSAGES: Record<number, string> = {
  0: 'Connection error. Please check if backend is running.',
  401: 'Your sign-in has expired. Please sign in again to continue.',
  403: 'This plan does not belong to the account you are signed in with. Please sign in again or start a new plan.',
  404: 'This planning session is no longer available on the server. Please start a new plan.',
  409: 'This plan is still being updated. Please wait a moment and try again, or start a new plan.',
  422: 'The planning service could not read this request. Please try again.',
  503: 'The planning service is temporarily unavailable. Please try again later.',
};

export function messageForStatus(status: number): string {
  return MESSAGES[status] ?? 'Something went wrong while contacting the planning service. Please try again.';
}

export function messageForError(error: unknown): string {
  return messageForStatus(error instanceof BackendError ? error.status : 0);
}

const isAbort = (error: unknown) => (error as { name?: string } | null)?.name === 'AbortError';

async function post(url: string, body: unknown, token: string, signal?: AbortSignal): Promise<Response> {
  try {
    return await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (isAbort(error)) throw error;
    throw new BackendError(0);
  }
}

async function tokenOrFail(getToken: TokenSource, forceRefresh: boolean): Promise<string> {
  let token: string | null = null;
  try {
    token = await getToken(forceRefresh);
  } catch {
    // The SDK error may carry account details; the status says enough.
  }
  if (!token) throw new BackendError(401);
  return token;
}

/**
 * POST as the signed-in user. A 401 is answered once with a freshly issued token;
 * a second 401 means the user has to sign in again. Nothing is sent without a token.
 */
export async function postAsUser(
  baseUrl: string, path: string, body: unknown, getToken: TokenSource, signal?: AbortSignal,
): Promise<Response> {
  const url = `${baseUrl.replace(/\/$/, '')}${path}`;
  let response = await post(url, body, await tokenOrFail(getToken, false), signal);
  if (response.status === 401) {
    response = await post(url, body, await tokenOrFail(getToken, true), signal);
  }
  if (!response.ok) throw new BackendError(response.status);
  return response;
}

const SESSION_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Ask the backend for a new planning session. The id is made by the server, never here. */
export async function createBackendSession(baseUrl: string, getToken: TokenSource): Promise<string> {
  const response = await postAsUser(baseUrl, '/sessions', {}, getToken);
  let sessionId: unknown;
  try {
    sessionId = (await response.json())?.session_id;
  } catch {
    sessionId = undefined;
  }
  if (typeof sessionId !== 'string' || !SESSION_ID.test(sessionId)) throw new BackendError(500);
  return sessionId;
}
