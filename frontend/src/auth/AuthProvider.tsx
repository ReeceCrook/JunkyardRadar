import { useQueryClient } from '@tanstack/react-query';
import {
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
} from 'react';

import { api, refreshAccessToken } from '@/api/client';
import { toApiError } from '@/api/errors';

import {
  AuthContext,
  type AuthContextValue,
  type Credentials,
  type Registration,
} from './AuthContext';
import { tokenStore } from './tokenStore';

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const token = useSyncExternalStore(tokenStore.subscribe, tokenStore.get);
  const [bootstrapped, setBootstrapped] = useState(false);

  // On first load, try the refresh cookie to restore a session from a previous visit.
  // (Safe under StrictMode's double-invoked effects: refreshAccessToken is single-flight.)
  useEffect(() => {
    void refreshAccessToken().finally(() => {
      setBootstrapped(true);
    });
  }, []);

  // Whenever we lose the token (logout, or refresh failed), drop cached user data so the
  // next user on this browser never sees the previous user's wanted list.
  useEffect(() => {
    if (token === null) queryClient.removeQueries();
  }, [token, queryClient]);

  const login = useCallback(async (body: Credentials) => {
    const { data, error, response } = await api.POST('/api/v1/auth/login', { body });
    if (data === undefined) throw toApiError(response.status, error);
    tokenStore.set(data.access_token);
  }, []);

  const register = useCallback(async (body: Registration) => {
    const { data, error, response } = await api.POST('/api/v1/auth/register', { body });
    if (data === undefined) throw toApiError(response.status, error);
    tokenStore.set(data.access_token);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.POST('/api/v1/auth/logout');
    } finally {
      tokenStore.clear(); // log out locally even if the network call fails
    }
  }, []);

  const status =
    !bootstrapped && token === null ? 'loading' : token ? 'authenticated' : 'anonymous';

  const value = useMemo<AuthContextValue>(
    () => ({ status, login, register, logout }),
    [status, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
