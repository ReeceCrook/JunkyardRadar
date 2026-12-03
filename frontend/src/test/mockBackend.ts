import { http, HttpResponse } from 'msw';

import type { components } from '@/api/schema';

import { server } from './server';

type User = components['schemas']['UserResponse'];

export const PASSWORD = 'correct-horse-battery';

export const userWithLocation: User = {
  id: 1,
  email: 'restorer@example.com',
  display_name: 'Chevelle Guy',
  home_zip: '80921',
  home_lat: 39.0609,
  home_lng: -104.8191,
  search_radius_miles: 100,
  email_alerts_enabled: true,
  has_location: true,
};

export const newUser: User = {
  ...userWithLocation,
  display_name: null,
  home_zip: null,
  home_lat: null,
  home_lng: null,
  has_location: false,
};

interface Options {
  /** Whether the browser holds a valid refresh cookie at page load. */
  loggedIn?: boolean;
  user?: User;
}

/**
 * A tiny stateful fake of the auth + /me API, enough to drive whole UI flows.
 * Tokens are "token-1", "token-2", …; only the latest one is accepted, like a real
 * server after the old one expires.
 */
export function mockBackend({ loggedIn = false, user = userWithLocation }: Options = {}) {
  const state = {
    loggedIn,
    user: { ...user },
    tokenCounter: 0,
    validToken: null as string | null,
    refreshCalls: 0,
  };

  const issue = () => {
    state.loggedIn = true;
    state.tokenCounter += 1;
    state.validToken = `token-${state.tokenCounter}`;
    return HttpResponse.json({
      access_token: state.validToken,
      token_type: 'bearer' as const,
      expires_in: 900,
    });
  };

  const authed = (request: Request) =>
    state.validToken !== null &&
    request.headers.get('Authorization') === `Bearer ${state.validToken}`;

  const unauthorized = () => HttpResponse.json({ detail: 'Not authenticated' }, { status: 401 });

  server.use(
    http.post('*/api/v1/auth/refresh', () => {
      state.refreshCalls += 1;
      return state.loggedIn ? issue() : unauthorized();
    }),
    http.post('*/api/v1/auth/login', async ({ request }) => {
      const body = (await request.json()) as { email: string; password: string };
      if (body.password !== PASSWORD) {
        return HttpResponse.json({ detail: 'Invalid email or password' }, { status: 401 });
      }
      return issue();
    }),
    http.post('*/api/v1/auth/register', async ({ request }) => {
      const body = (await request.json()) as { email: string };
      state.user = { ...newUser, email: body.email };
      return issue();
    }),
    http.post('*/api/v1/auth/logout', () => {
      state.loggedIn = false;
      state.validToken = null;
      return new HttpResponse(null, { status: 204 });
    }),
    http.get('*/api/v1/me', ({ request }) =>
      authed(request) ? HttpResponse.json(state.user) : unauthorized(),
    ),
    http.patch('*/api/v1/me', async ({ request }) => {
      if (!authed(request)) return unauthorized();
      Object.assign(state.user, await request.json());
      return HttpResponse.json(state.user);
    }),
    http.put('*/api/v1/me/location', async ({ request }) => {
      if (!authed(request)) return unauthorized();
      const body = (await request.json()) as { zip?: string; radius_miles: number };
      if (body.zip === '00000') {
        return HttpResponse.json({ detail: 'Unknown ZIP code: 00000' }, { status: 422 });
      }
      Object.assign(state.user, {
        home_zip: body.zip ?? null,
        home_lat: 39.06,
        home_lng: -104.82,
        search_radius_miles: body.radius_miles,
        has_location: true,
      });
      return HttpResponse.json(state.user);
    }),
  );

  return state;
}
