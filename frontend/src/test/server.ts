import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';

/** Defaults: API healthy, no session. Tests layer more with `mockBackend()` or `server.use()`. */
export const handlers = [
  http.get('*/api/v1/health', () => HttpResponse.json({ status: 'ok' })),
  // The nav asks for this on every page.
  http.get('*/api/v1/matches/summary', () =>
    HttpResponse.json({ total: 0, unseen: 0, several: 0, by_yard: [] }),
  ),
  http.post('*/api/v1/auth/refresh', () =>
    HttpResponse.json({ detail: 'No refresh token' }, { status: 401 }),
  ),
];

export const server = setupServer(...handlers);
