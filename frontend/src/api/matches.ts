import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api } from './client';
import { toApiError } from './errors';
import type { components } from './schema';

export type Match = components['schemas']['MatchOut'];

export interface MatchFilters {
  wantedPartId?: number;
  yardSlug?: string;
  includeDeparted?: boolean;
  /** Only cars that could supply more than one part, most parts first. */
  several?: boolean;
  limit: number;
  offset?: number;
}

/** Everything under this key depends on the wanted list and home location. */
export const matchesKey = ['matches'] as const;

/** New arrivals turn up on their own, so refetch while a page is open. */
const REFRESH_MS = 60_000;

export function useMatches(filters: MatchFilters) {
  return useQuery({
    queryKey: [...matchesKey, 'list', filters],
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/matches', {
        params: {
          query: {
            wanted_part_id: filters.wantedPartId,
            yard: filters.yardSlug,
            include_departed: filters.includeDeparted,
            several: filters.several,
            limit: filters.limit,
            offset: filters.offset,
          },
        },
      });
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS,
  });
}

const summaryKey = [...matchesKey, 'summary'] as const;

/** `enabled: false` where the user may not be able to have matches yet. */
export function useMatchSummary({ enabled = true } = {}) {
  return useQuery({
    queryKey: summaryKey,
    enabled,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/matches/summary');
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
    refetchInterval: REFRESH_MS,
  });
}

/** Tell the server these cars were on screen. The list keeps its "New" labels until it refetches. */
export function useMarkSeen() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (ids: number[]) => {
      const { error, response } = await api.POST('/api/v1/matches/seen', { body: { ids } });
      if (!response.ok) throw toApiError(response.status, error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: summaryKey }),
  });
}
