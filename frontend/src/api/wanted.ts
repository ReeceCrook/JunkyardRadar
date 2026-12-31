import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api } from './client';
import { toApiError } from './errors';
import { matchesKey } from './matches';
import type { components } from './schema';

export type WantedPart = components['schemas']['WantedPartOut'];
export type Criterion = components['schemas']['CriterionOut'];
export type CriterionIn = components['schemas']['CriterionIn'];
export type WantedPartCreate = components['schemas']['WantedPartCreate'];
export type WantedPartUpdate = components['schemas']['WantedPartUpdate'];

export const wantedKeys = {
  all: ['wanted-parts'] as const,
  one: (id: number) => ['wanted-parts', id] as const,
};

export function useWantedParts() {
  return useQuery({
    queryKey: wantedKeys.all,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/wanted-parts');
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
  });
}

export function useWantedPart(id: number | null) {
  return useQuery({
    queryKey: wantedKeys.one(id ?? 0),
    enabled: id !== null,
    queryFn: async () => {
      const { data, error, response } = await api.GET('/api/v1/wanted-parts/{part_id}', {
        params: { path: { part_id: id ?? 0 } },
      });
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
  });
}

export function useCreateWantedPart() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: WantedPartCreate) => {
      const { data, error, response } = await api.POST('/api/v1/wanted-parts', { body });
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
    onSuccess: (part) => {
      queryClient.setQueryData(wantedKeys.one(part.id), part);
      void queryClient.invalidateQueries({ queryKey: wantedKeys.all, exact: true });
      void queryClient.invalidateQueries({ queryKey: matchesKey });
    },
  });
}

export function useUpdateWantedPart(id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: WantedPartUpdate) => {
      const { data, error, response } = await api.PATCH('/api/v1/wanted-parts/{part_id}', {
        params: { path: { part_id: id } },
        body,
      });
      if (data === undefined) throw toApiError(response.status, error);
      return data;
    },
    onSuccess: (part) => {
      queryClient.setQueryData(wantedKeys.one(part.id), part);
      queryClient.setQueryData<WantedPart[]>(wantedKeys.all, (list) =>
        list?.map((p) => (p.id === part.id ? part : p)),
      );
      void queryClient.invalidateQueries({ queryKey: matchesKey });
    },
  });
}

export function useDeleteWantedPart() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) => {
      const { error, response } = await api.DELETE('/api/v1/wanted-parts/{part_id}', {
        params: { path: { part_id: id } },
      });
      if (!response.ok) throw toApiError(response.status, error);
      return id;
    },
    onSuccess: (id) => {
      queryClient.removeQueries({ queryKey: wantedKeys.one(id) });
      queryClient.setQueryData<WantedPart[]>(wantedKeys.all, (list) =>
        list?.filter((p) => p.id !== id),
      );
      void queryClient.invalidateQueries({ queryKey: matchesKey });
    },
  });
}
