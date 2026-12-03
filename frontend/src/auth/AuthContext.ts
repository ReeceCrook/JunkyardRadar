import { createContext, useContext } from 'react';

import type { components } from '@/api/schema';

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous';
export type Credentials = components['schemas']['LoginRequest'];
export type Registration = components['schemas']['RegisterRequest'];

export interface AuthContextValue {
  status: AuthStatus;
  login: (credentials: Credentials) => Promise<void>;
  register: (registration: Registration) => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (ctx === null) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}
