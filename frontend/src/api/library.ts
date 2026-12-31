import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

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
