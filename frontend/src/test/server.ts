import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';

/** Defaults: API healthy, no session. Tests layer more with `mockBackend()` or `server.use()`. */
export const handlers = [
  http.get('*/api/v1/health', () => HttpResponse.json({ status: 'ok' })),
  http.post('*/api/v1/auth/refresh', () =>
    HttpResponse.json({ detail: 'No refresh token' }, { status: 401 }),
  ),
];

export const server = setupServer(...handlers);
