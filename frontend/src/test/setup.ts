import '@testing-library/jest-dom/vitest';

import { cleanup } from '@testing-library/react';
import { afterAll, afterEach, beforeAll } from 'vitest';

import { tokenStore } from '@/auth/tokenStore';

import { server } from './server';

// MSW intercepts fetch at the network layer, so components use the real API client.
beforeAll(() => {
  server.listen({ onUnhandledFrame: 'error' });
});
afterEach(() => {
  server.resetHandlers();
  cleanup();
  tokenStore.clear(); // module-level state; reset so tests don't leak sessions
});
afterAll(() => {
  server.close();
});
