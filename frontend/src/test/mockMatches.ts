import { http, HttpResponse } from 'msw';

import type { components } from '@/api/schema';

import { server } from './server';

type S = components['schemas'];
type Match = S['MatchOut'];
type Yard = S['YardSummary'];

export function yard(id: number, overrides: Partial<Yard> = {}): Yard {
  return {
    id,
    slug: `yard-${String(id)}`,
    name: `Yard ${String(id)}`,
    city: 'Pueblo',
    state: 'CO',
    lat: 38.3 + id / 10,
    lng: -104.6,
    distance_miles: 10 * id,
    active_vehicle_count: 250,
    last_ingested_at: '2026-12-03T12:00:00Z',
    ...overrides,
  };
}

interface MatchOptions {
  at?: Yard;
  parts?: Match['parts'];
  vehicle?: Partial<Match['vehicle']>;
  isNew?: boolean;
}

export function match(
  id: number,
  { at = yard(1), parts, vehicle, isNew = false }: MatchOptions = {},
): Match {
  return {
    id,
    is_new: isNew,
    vehicle: {
      id,
      external_id: `S${String(id)}`,
      year: 1970,
      make: 'Chevrolet',
      model: 'Chevelle',
      raw_make: 'CHEVY',
      raw_model: 'CHEVELLE',
      body_style: null,
      color: 'RED',
      row: '12',
      stall: '4',
      vin: null,
      photo_url: null,
      arrived_on: '2026-12-01',
      first_seen_at: '2026-12-02T12:00:00Z',
      removed_at: null,
      ...vehicle,
    },
    yard: {
      id: at.id,
      slug: at.slug,
      name: at.name,
      city: at.city,
      state: at.state,
      distance_miles: at.distance_miles,
    },
    parts: parts ?? [
      { id: 1, name: '12-bolt rear end', unconfirmed: false, listed: true, fit: null },
    ],
  };
}

/** Yards and the match feed, filtered and paged like the server does it. */
export function mockMatches({
  matches = [],
  yards = [],
}: { matches?: Match[]; yards?: Yard[] } = {}) {
  const seen = new Set<number>();
  const here = matches.filter((m) => m.vehicle.removed_at === null);
  server.use(
    http.get('*/api/v1/yards', () => HttpResponse.json(yards)),
    http.get('*/api/v1/matches/summary', () =>
      HttpResponse.json({
        total: here.length,
        unseen: here.filter((m) => m.is_new && !seen.has(m.id)).length,
        several: here.filter((m) => m.parts.length > 1).length,
        by_yard: yards
          .map((y) => ({ yard_id: y.id, count: here.filter((m) => m.yard.id === y.id).length }))
          .filter((y) => y.count > 0),
      }),
    ),
    http.post('*/api/v1/matches/seen', async ({ request }) => {
      const { ids } = (await request.json()) as S['SeenIn'];
      for (const id of ids) seen.add(id);
      return new HttpResponse(null, { status: 204 });
    }),
    http.get('*/api/v1/matches', ({ request }) => {
      const q = new URL(request.url).searchParams;
      const part = q.get('wanted_part_id');
      const slug = q.get('yard');
      const limit = Number(q.get('limit'));
      const offset = Number(q.get('offset') ?? 0);
      const found = (q.get('include_departed') === 'true' ? matches : here).filter(
        (m) =>
          (q.get('several') !== 'true' || m.parts.length > 1) &&
          (part === null || m.parts.some((p) => p.id === Number(part))) &&
          (slug === null || m.yard.slug === slug),
      );
      return HttpResponse.json({
        items: found.slice(offset, offset + limit),
        total: found.length,
        limit,
        offset,
      });
    }),
  );
}
