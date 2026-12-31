import { http, HttpResponse } from 'msw';

import type { components } from '@/api/schema';

import { server } from './server';

type S = components['schemas'];
type WantedPart = S['WantedPartOut'];
type CriterionIn = S['CriterionIn'];
type LibraryPart = S['InterchangePartOut'];

export const platforms: S['PlatformOut'][] = [
  {
    id: 1,
    code: 'GM-A',
    name: 'GM A-body (RWD)',
    manufacturer_group: 'GM',
    notes: null,
    year_start: 1964,
    year_end: 1977,
    members: [
      { make: 'Chevrolet', model: 'Chevelle', year_start: 1964, year_end: 1977 },
      { make: 'Chevrolet', model: 'Monte Carlo', year_start: 1970, year_end: 1977 },
      { make: 'Pontiac', model: 'GTO', year_start: 1964, year_end: 1973 },
    ],
  },
  {
    id: 2,
    code: 'FORD-FOX',
    name: 'Ford Fox platform',
    manufacturer_group: 'Ford',
    notes: null,
    year_start: 1978,
    year_end: 1993,
    members: [{ make: 'Ford', model: 'Mustang', year_start: 1979, year_end: 1993 }],
  },
];
export const makes: S['MakeOut'][] = [
  { id: 1, name: 'Chevrolet' },
  { id: 2, name: 'Ford' },
];
const models: Record<number, S['ModelOut'][]> = {
  1: [
    {
      id: 10,
      make_id: 1,
      name: 'Chevelle',
      year_start: 1964,
      year_end: 1977,
      platform_codes: ['GM-A'],
    },
    {
      id: 11,
      make_id: 1,
      name: 'Camaro',
      year_start: 1967,
      year_end: null,
      platform_codes: ['GM-F'],
    },
  ],
  2: [],
};
const bodyStyles: S['BodyStyleOut'][] = [{ id: 1, code: '2DR-HT', name: '2-door hardtop' }];

/** A rough stand-in for the server's description and coverage. */
function toCriterionOut(c: CriterionIn, id: number): S['CriterionOut'] {
  const years = `${String(c.year_start)}–${String(c.year_end)}`;
  const platform = platforms.find((p) => p.id === c.platform_id);
  const make = makes.find((m) => m.id === c.make_id);
  const model = models[c.make_id ?? 0]?.find((m) => m.id === c.model_id);
  const vehicle = platform
    ? platform.name
    : model
      ? `${make?.name ?? ''} ${model.name}`
      : `Any ${make?.name ?? ''}`;
  return {
    id,
    platform: platform ? { id: platform.id, name: platform.name, code: platform.code } : null,
    make: make ? { id: make.id, name: make.name } : null,
    model: model ? { id: model.id, name: model.name } : null,
    year_start: c.year_start,
    year_end: c.year_end,
    body_style: null,
    engine: null,
    summary: `${vehicle}, ${years}`,
    covers: platform
      ? platform.members.map((m, i) => ({
          make_id: 1, make: m.make, model_id: 100 + i, model: m.model,
          year_start: c.year_start, year_end: c.year_end,
        })) // prettier-ignore
      : [],
  };
}

export function mockWanted(initial: WantedPart[] = [], library: LibraryPart[] = []) {
  const state = {
    parts: structuredClone(initial),
    library: structuredClone(library),
    nextId: 100,
    requests: [] as { method: string; body: unknown }[],
  };

  const build = (id: number, body: S['WantedPartCreate'], prev?: WantedPart): WantedPart => ({
    id,
    name: body.name,
    notes: body.notes ?? null,
    is_active: body.is_active,
    created_at: prev?.created_at ?? '2026-12-03T12:00:00Z',
    updated_at: '2026-12-03T12:00:00Z',
    criteria: (body.criteria ?? []).map((c, i) => toCriterionOut(c, id * 10 + i)),
    interchange_part: state.library.find((p) => p.id === body.interchange_part_id) ?? null,
  });

  // Mirrors one real server rule so tests can exercise server-side errors.
  const invalid = (criteria: CriterionIn[] | null | undefined) =>
    criteria?.some((c) => c.model_id === 11 && c.year_start < 1967)
      ? HttpResponse.json(
          {
            detail:
              "Vehicle 1: the Chevrolet Camaro wasn't built in 1960–1965 (built 1967–2002, 2010–2024)",
          },
          { status: 422 },
        )
      : null;

  server.use(
    http.get('*/api/v1/catalog/platforms', () => HttpResponse.json(platforms)),
    http.get('*/api/v1/catalog/makes', () => HttpResponse.json(makes)),
    http.get('*/api/v1/catalog/makes/:id/models', ({ params }) =>
      HttpResponse.json(models[Number(params.id)] ?? []),
    ),
    http.get('*/api/v1/catalog/body-styles', () => HttpResponse.json(bodyStyles)),

    http.get('*/api/v1/interchange-parts', () => HttpResponse.json(state.library)),
    // Roughly the server's rule: exact, ignoring everything but letters and digits.
    http.get('*/api/v1/interchange-parts/by-number', ({ request }) => {
      const key = (s: string) => s.toUpperCase().replace(/[^A-Z0-9]/g, '');
      const typed = key(new URL(request.url).searchParams.get('number') ?? '');
      if (typed.length < 4) {
        return HttpResponse.json({ detail: 'Enter the whole number' }, { status: 422 });
      }
      return HttpResponse.json(
        state.library.flatMap((part): S['NumberMatchOut'][] => {
          for (const matched_on of ['part_number', 'casting_number'] as const) {
            const text = matched_on === 'part_number' ? part.part_number : part.casting_numbers;
            const numbers = (text ?? '').split(' / ');
            const matched_number = numbers.find((n) => key(n) === typed);
            if (matched_number === undefined) continue;
            const other_numbers = numbers.filter((n) => n !== matched_number);
            const vehicles = part.fitments.map(({ summary, confidence }) => ({
              summary,
              confidence,
            }));
            return [{ part, matched_on, matched_number, other_numbers, vehicles }];
          }
          return [];
        }),
      );
    }),
    http.post('*/api/v1/interchange-parts', async ({ request }) => {
      const body = (await request.json()) as S['InterchangePartIn'];
      state.requests.push({ method: 'POST', body });
      const part = libraryPart({ id: state.nextId++, name: body.name });
      state.library.push(part);
      return HttpResponse.json(part, { status: 201 });
    }),
    http.put('*/api/v1/interchange-parts/:id', async ({ request }) => {
      const body = (await request.json()) as S['InterchangePartIn'];
      state.requests.push({ method: 'PUT', body });
      return HttpResponse.json(state.library[0]);
    }),
    http.put('*/api/v1/interchange-parts/:id/fitments/:fitmentId/vote', async (info) => {
      const body = (await info.request.json()) as S['VoteIn'];
      state.requests.push({ method: 'PUT', body });
      const part = state.library.find((p) => p.id === Number(info.params.id));
      if (part) {
        part.fitments = part.fitments.map((f) => ({
          ...f,
          my_vote: body.fits,
          confirm_count: body.fits === true ? 1 : 0,
          dispute_count: body.fits === false ? 1 : 0,
        }));
      }
      return HttpResponse.json(part);
    }),
    http.delete('*/api/v1/interchange-parts/:id', () =>
      HttpResponse.json({ detail: 'Still used on your wanted list by: Axle.' }, { status: 409 }),
    ),

    http.get('*/api/v1/wanted-parts', () => HttpResponse.json(state.parts)),
    http.get('*/api/v1/wanted-parts/:id', ({ params }) => {
      const part = state.parts.find((p) => p.id === Number(params.id));
      return part
        ? HttpResponse.json(part)
        : HttpResponse.json({ detail: 'Wanted part not found' }, { status: 404 });
    }),
    http.post('*/api/v1/wanted-parts', async ({ request }) => {
      const body = (await request.json()) as S['WantedPartCreate'];
      state.requests.push({ method: 'POST', body });
      const error = invalid(body.criteria);
      if (error) return error;
      const part = build(state.nextId++, body);
      state.parts.unshift(part);
      return HttpResponse.json(part, { status: 201 });
    }),
    http.patch('*/api/v1/wanted-parts/:id', async ({ params, request }) => {
      const body = (await request.json()) as S['WantedPartUpdate'];
      state.requests.push({ method: 'PATCH', body });
      const error = invalid(body.criteria);
      if (error) return error;
      const i = state.parts.findIndex((p) => p.id === Number(params.id));
      const prev = state.parts[i];
      if (!prev) return HttpResponse.json({ detail: 'Wanted part not found' }, { status: 404 });
      const next = build(
        prev.id,
        {
          name: body.name ?? prev.name,
          notes: 'notes' in body ? body.notes : prev.notes,
          is_active: body.is_active ?? prev.is_active,
          interchange_part_id:
            'interchange_part_id' in body ? body.interchange_part_id : prev.interchange_part?.id,
          criteria: body.criteria ?? prev.criteria.map((c) => ({
          platform_id: c.platform?.id ?? null, make_id: c.make?.id ?? null,
          model_id: c.model?.id ?? null, year_start: c.year_start, year_end: c.year_end,
        })), // prettier-ignore
        },
        prev,
      );
      state.parts[i] = next;
      return HttpResponse.json(next);
    }),
    http.delete('*/api/v1/wanted-parts/:id', ({ params }) => {
      state.requests.push({ method: 'DELETE', body: Number(params.id) });
      state.parts = state.parts.filter((p) => p.id !== Number(params.id));
      return new HttpResponse(null, { status: 204 });
    }),
  );

  return state;
}

/** A saved part as the server would return it. */
export function savedPart(overrides: Partial<WantedPart> = {}): WantedPart {
  return {
    id: 1,
    name: '12-bolt rear end',
    notes: '3.73 gears preferred',
    is_active: true,
    created_at: '2026-12-01T12:00:00Z',
    updated_at: '2026-12-01T12:00:00Z',
    criteria: [toCriterionOut({ platform_id: 1, year_start: 1968, year_end: 1972 }, 11)],
    interchange_part: null,
    ...overrides,
  };
}

/** A library part as the server would return it, fitting the 1970–1972 Chevelle. */
export function libraryPart(overrides: Partial<LibraryPart> = {}): LibraryPart {
  return {
    id: 50,
    name: 'Rear axle',
    part_number: '123',
    casting_numbers: null,
    notes: null,
    is_sample: false,
    is_shared: false,
    is_mine: true,
    is_public: false,
    is_retired: false,
    fitments: [
      {
        id: 500,
        make: { id: 1, name: 'Chevrolet' },
        model: { id: 10, name: 'Chevelle' },
        year_start: 1970,
        year_end: 1972,
        body_style: null,
        summary: 'Chevrolet Chevelle, 1970–1972',
        source_kind: 'factory_book',
        confidence: 'high',
        source: 'Test book, p. 1',
        source_url: null,
        check_note: 'Lug count',
        confirm_count: 0,
        dispute_count: 0,
        my_vote: null,
      },
    ],
    ...overrides,
  };
}
