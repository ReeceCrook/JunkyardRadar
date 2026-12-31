import { useQuery } from '@tanstack/react-query';

import { api } from './client';
import { toApiError } from './errors';
import type { components } from './schema';

export type Make = components['schemas']['MakeOut'];
export type CatalogModel = components['schemas']['ModelOut'];
export type Platform = components['schemas']['PlatformOut'];
export type BodyStyle = components['schemas']['BodyStyleOut'];

// The catalog only changes when the backend restarts with new seed data, so cache it
// for the session instead of refetching on every form mount.
const CATALOG = { staleTime: Infinity, gcTime: Infinity } as const;

export function useMakes() {
  return useQuery({
    queryKey: ['catalog', 'makes'],
    ...CATALOG,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/catalog/makes');
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
  });
}

export function useModels(makeId: number | null) {
  return useQuery({
    queryKey: ['catalog', 'models', makeId],
    enabled: makeId !== null,
    ...CATALOG,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/catalog/makes/{make_id}/models', {
        params: { path: { make_id: makeId ?? 0 } },
      });
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
  });
}

export function usePlatforms() {
  return useQuery({
    queryKey: ['catalog', 'platforms'],
    ...CATALOG,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/catalog/platforms');
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
  });
}

export function useBodyStyles() {
  return useQuery({
    queryKey: ['catalog', 'body-styles'],
    ...CATALOG,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/catalog/body-styles');
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
  });
}

/** "1964–1977", "1999–present" */
export function formatYears(start: number | null, end: number | null): string {
  if (start === null) return '';
  return `${start}–${end ?? 'present'}`;
}
