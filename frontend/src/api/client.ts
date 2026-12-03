import createClient from 'openapi-fetch';

import { tokenStore } from '@/auth/tokenStore';

import type { paths } from './schema';

/**
 * Typed API clients. `paths` is generated from the backend's OpenAPI schema
 * (`npm run gen:api`), so request params and response bodies are checked at compile
 * time and never hand-written.
 *
 * - `baseUrl`: the page's own origin; Vite proxies `/api` to the backend. (Not '' because
 *   Node's fetch, used in tests, rejects relative URLs.)
 * - `fetch` is looked up on every call. openapi-fetch otherwise captures `globalThis.fetch`
 *   at import time, *before* MSW patches it in tests, so mocks would be bypassed.
 */
const baseUrl = globalThis.location.origin;

/** No auth handling. Used for the refresh call itself, so it can't recurse. */
const rawApi = createClient<paths>({
  baseUrl,
  fetch: (request) => globalThis.fetch(request),
});

let refreshing: Promise<boolean> | null = null;

/**
 * Trade the refresh cookie for a new access token. Resolves true on success.
 *
 * Refresh tokens rotate, and the server treats a reused token as theft and logs the user
 * out everywhere. So two refreshes must never send the same cookie:
 * - Within a tab, concurrent callers share one in-flight promise (single-flight).
 * - Across tabs, the Web Locks API serializes refreshes. The second tab's request goes
 *   out after the first finished, so the browser attaches the *rotated* cookie.
 */
export function refreshAccessToken(): Promise<boolean> {
  refreshing ??= withRefreshLock(async () => {
    const { data, response } = await rawApi.POST('/api/v1/auth/refresh');
    if (!response.ok || data === undefined) {
      tokenStore.clear();
      return false;
    }
    tokenStore.set(data.access_token);
    return true;
  }).finally(() => {
    refreshing = null;
  });
  return refreshing;
}

async function withRefreshLock(fn: () => Promise<boolean>): Promise<boolean> {
  // jsdom (tests) and some older browsers lack Web Locks; degrade to single-tab safety.
  if (typeof navigator !== 'undefined' && 'locks' in navigator) {
    return await navigator.locks.request('jr-auth-refresh', fn);
  }
  return fn();
}

function withAuth(request: Request): Request {
  const token = tokenStore.get();
  if (token !== null) request.headers.set('Authorization', `Bearer ${token}`);
  return request;
}

/**
 * Attach the access token; on a 401, refresh once and replay the request. Access tokens
 * last 15 minutes, so this runs silently a few times an hour.
 */
async function authFetch(request: Request): Promise<Response> {
  const replay = request.clone(); // a body can only be read once, so keep a copy
  const response = await globalThis.fetch(withAuth(request));
  if (response.status !== 401 || new URL(request.url).pathname.startsWith('/api/v1/auth/')) {
    return response;
  }
  if (!(await refreshAccessToken())) return response;
  return globalThis.fetch(withAuth(replay));
}

export const api = createClient<paths>({ baseUrl, fetch: authFetch });
