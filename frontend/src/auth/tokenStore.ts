/**
 * The access token lives only in memory (a module variable), never in localStorage.
 * XSS can't read it out of storage, and closing the tab drops it. The httpOnly refresh
 * cookie restores a session on reload.
 *
 * Shaped as an external store so React can subscribe with useSyncExternalStore.
 * Arrow functions so they can be passed around unbound (e.g. to useSyncExternalStore).
 */
type Listener = () => void;

let token: string | null = null;
const listeners = new Set<Listener>();

const get = (): string | null => token;

const set = (next: string | null): void => {
  if (next === token) return;
  token = next;
  listeners.forEach((l) => {
    l();
  });
};

const clear = (): void => {
  set(null);
};

const subscribe = (listener: Listener): (() => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export const tokenStore = { get, set, clear, subscribe } as const;
