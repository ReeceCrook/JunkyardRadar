import { tokenStore } from '@/auth/tokenStore';
import { mockBackend } from '@/test/mockBackend';

import { api, refreshAccessToken } from './client';

describe('api client auth handling', () => {
  it('attaches the access token', async () => {
    const backend = mockBackend({ loggedIn: true });
    await refreshAccessToken();
    const { response } = await api.GET('/api/v1/me');
    expect(response.status).toBe(200);
    expect(backend.refreshCalls).toBe(1);
  });

  it('refreshes once and replays the request when the access token has expired', async () => {
    const backend = mockBackend({ loggedIn: true });
    tokenStore.set('expired-token');

    const { data, response } = await api.GET('/api/v1/me');

    expect(response.status).toBe(200);
    expect(data?.email).toBe('restorer@example.com');
    expect(backend.refreshCalls).toBe(1);
    expect(tokenStore.get()).toBe('token-1');
  });

  it('shares one refresh between concurrent 401s (rotation must never double-spend)', async () => {
    const backend = mockBackend({ loggedIn: true });
    tokenStore.set('expired-token');

    const results = await Promise.all([
      api.GET('/api/v1/me'),
      api.GET('/api/v1/me'),
      api.GET('/api/v1/me'),
    ]);

    expect(results.map((r) => r.response.status)).toEqual([200, 200, 200]);
    expect(backend.refreshCalls).toBe(1);
  });

  it('replays requests with a body after refreshing', async () => {
    const backend = mockBackend({ loggedIn: true });
    tokenStore.set('expired-token');

    const { data } = await api.PATCH('/api/v1/me', { body: { display_name: 'Replayed' } });

    expect(data?.display_name).toBe('Replayed');
    expect(backend.refreshCalls).toBe(1);
  });

  it('clears the session when refresh fails', async () => {
    mockBackend({ loggedIn: false });
    tokenStore.set('expired-token');

    const { response } = await api.GET('/api/v1/me');

    expect(response.status).toBe(401);
    expect(tokenStore.get()).toBeNull();
  });
});
