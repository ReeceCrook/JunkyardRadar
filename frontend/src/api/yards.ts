import { useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';

import { api } from './client';
import { toApiError } from './errors';
import { useMatchSummary } from './matches';
import type { components } from './schema';

export type Yard = components['schemas']['YardSummary'];
export type YardWithMatches = Yard & { matchCount: number };

export const yardsKey = ['yards'] as const;

/** Yards within the user's radius, nearest first. */
export function useYards() {
  return useQuery({
    queryKey: yardsKey,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/yards');
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
  });
}

/** Yards in range with how many matching cars each has now. */
export function useYardsWithMatches() {
  const yards = useYards();
  const summary = useMatchSummary();
  // Stable between renders, so the map doesn't rebuild its markers each time.
  const withMatches = useMemo(() => {
    const counts = new Map(summary.data?.by_yard.map((y) => [y.yard_id, y.count]));
    return yards.data?.map((y): YardWithMatches => ({ ...y, matchCount: counts.get(y.id) ?? 0 }));
  }, [yards.data, summary.data]);
  return {
    isPending: yards.isPending || summary.isPending,
    error: yards.error ?? summary.error,
    yards: withMatches,
    totalMatches: summary.data?.total,
    severalMatches: summary.data?.several,
  };
}
