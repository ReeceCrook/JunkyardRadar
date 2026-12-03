import createClient from 'openapi-fetch';

import type { paths } from './schema';

/**
 * Typed API client. `paths` is generated from the backend's OpenAPI schema
 * (`npm run gen:api`), so request params and response bodies are checked at compile
 * time and never hand-written.
 *
 * - `baseUrl`: the page's own origin; Vite proxies `/api` to the backend. (Not '' because
 *   Node's fetch, used in tests, rejects relative URLs.)
 * - `fetch`: looked up on every call. openapi-fetch otherwise captures `globalThis.fetch`
 *   when this module is imported, *before* MSW patches it in tests, so mocks would be
 *   bypassed.
 */
export const api = createClient<paths>({
  baseUrl: globalThis.location.origin,
  fetch: (request) => globalThis.fetch(request),
});
