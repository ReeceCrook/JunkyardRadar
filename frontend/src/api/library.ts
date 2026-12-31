import { skipToken, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api } from './client';
import { toApiError } from './errors';
import { matchesKey } from './matches';
import type { components } from './schema';
import { wantedKeys } from './wanted';

export type LibraryPart = components['schemas']['InterchangePartOut'];
export type LibraryPartIn = components['schemas']['InterchangePartIn'];
export type Fitment = components['schemas']['FitmentOut'];
export type FitmentIn = components['schemas']['FitmentIn'];
export type Confidence = Fitment['confidence'];
export type SourceKind = Fitment['source_kind'];

export type NumberMatch = components['schemas']['NumberMatchOut'];

export const libraryKey = ['library'] as const;

export function useLibrary() {
  return useQuery({
    queryKey: libraryKey,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/interchange-parts');
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
  });
}

/** The library parts with exactly this number, and the cars each came from. */
export function useNumberLookup(number: string) {
  return useQuery({
    // Under the library's key, so a vote or an edit refreshes it too.
    queryKey: [...libraryKey, 'by-number', number],
    queryFn:
      number === ''
        ? skipToken
        : async () => {
            const { data, error, response } = await api.GET('/api/v1/interchange-parts/by-number', {
              params: { query: { number } },
            });
            if (data === undefined) throw toApiError(response.status, error);
            return data;
          },
  });
}

/** Wanted parts show the library part they link to, and matches depend on it. */
function useInvalidate() {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: libraryKey });
    void queryClient.invalidateQueries({ queryKey: wantedKeys.all });
    void queryClient.invalidateQueries({ queryKey: matchesKey });
  };
}

/** Adds a part, or replaces the one with this id. */
export function useSaveLibraryPart(id: number | null) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (body: LibraryPartIn) => {
      const { data, error, response } =
        id === null
          ? await api.POST('/api/v1/interchange-parts', { body })
          : await api.PUT('/api/v1/interchange-parts/{part_id}', {
              params: { path: { part_id: id } },
              body,
            });
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
    onSuccess: invalidate,
  });
}

/** Say whether someone else's shared fitment is right. Null takes the vote back. */
export function useVoteOnFitment() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (vote: { partId: number; fitmentId: number; fits: boolean | null }) => {
      const { error, response } = await api.PUT(
        '/api/v1/interchange-parts/{part_id}/fitments/{fitment_id}/vote',
        {
          params: { path: { part_id: vote.partId, fitment_id: vote.fitmentId } },
          body: { fits: vote.fits },
        },
      );
      if (!response.ok) throw toApiError(response.status, error);
    },
    onSuccess: invalidate,
  });
}

export function useDeleteLibraryPart() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (id: number) => {
      const { error, response } = await api.DELETE('/api/v1/interchange-parts/{part_id}', {
        params: { path: { part_id: id } },
      });
      if (!response.ok) throw toApiError(response.status, error);
    },
    onSuccess: invalidate,
  });
}
