import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api } from './client';
import { toApiError } from './errors';
import { matchesKey } from './matches';
import type { components } from './schema';
import { yardsKey } from './yards';

export type User = components['schemas']['UserResponse'];
export type LocationUpdate = components['schemas']['LocationUpdate'];
export type UserUpdate = components['schemas']['UserUpdate'];

export const meQueryKey = ['me'] as const;

export function useMe(enabled = true) {
  return useQuery({
    queryKey: meQueryKey,
    enabled,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/me');
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
  });
}

export function useSetLocation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: LocationUpdate) => {
      const { data, error, response } = await api.PUT('/api/v1/me/location', { body });
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
    onSuccess: (user) => {
      queryClient.setQueryData(meQueryKey, user);
      // Different yards may be in range now.
      void queryClient.invalidateQueries({ queryKey: yardsKey });
      void queryClient.invalidateQueries({ queryKey: matchesKey });
    },
  });
}

export function useUpdateMe() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: UserUpdate) => {
      const { data, error, response } = await api.PATCH('/api/v1/me', { body });
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
    onSuccess: (user) => {
      queryClient.setQueryData(meQueryKey, user);
    },
  });
}
