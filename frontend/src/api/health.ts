import { useQuery } from '@tanstack/react-query';

import { api } from './client';

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: async () => {
      const { data, response } = await api.GET('/api/v1/health');
      if (!response.ok || data === undefined) throw new Error('API unreachable');
      return data;
    },
    refetchInterval: 30_000,
  });
}
