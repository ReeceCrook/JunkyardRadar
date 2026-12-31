import { useEffect } from 'react';
import { useSearchParams } from 'react-router';

import { useMarkSeen, useMatches } from '@/api/matches';
import { useWantedParts } from '@/api/wanted';
import { useYards } from '@/api/yards';
import { FormError, SelectField } from '@/components/form';
import { PageHeading } from '@/components/PageHeading';
import { Spinner } from '@/components/Spinner';
import { countOf } from '@/features/matches/format';
import { MatchCard } from '@/features/matches/MatchCard';

const PAGE_SIZE = 25;

function positiveInt(value: string | null): number | undefined {
  return value !== null && /^[1-9]\d{0,8}$/.test(value) ? Number(value) : undefined;
}

/** Filters live in the URL, so the map and dashboard can link to them and Back works. */
export function MatchesPage() {
  const [params, setParams] = useSearchParams();
  const partId = positiveInt(params.get('part'));
  const yardSlug = params.get('yard') ?? undefined;
  const includeDeparted = params.get('departed') === '1';
  const several = params.get('several') === '1';
  const page = positiveInt(params.get('page')) ?? 1;

  const parts = useWantedParts();
  const yards = useYards();
  const matches = useMatches({
    wantedPartId: partId,
    yardSlug,
    includeDeparted,
    several,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });

  const { mutate: markSeen } = useMarkSeen();
  const shown = matches.data?.items;
  useEffect(() => {
    const unseen = shown?.filter((m) => m.is_new).map((m) => m.id) ?? [];
    if (unseen.length > 0) markSeen(unseen);
  }, [shown, markSeen]);

  const update = (key: string, value: string) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (key !== 'page') next.delete('page'); // a new filter starts from the first page
      if (value) next.set(key, value);
      else next.delete(key);
      return next;
    });
  };

  const filtered = partId !== undefined || yardSlug !== undefined || several;
  const activeParts = parts.data?.filter((p) => p.is_active) ?? [];
  const pages = matches.data ? Math.max(1, Math.ceil(matches.data.total / PAGE_SIZE)) : 1;

  return (
    <section>
      <PageHeading>Matches</PageHeading>
      <div className="mt-4 mb-6 flex flex-wrap items-end gap-4">
        <SelectField
          label="Part"
          value={partId ?? ''}
          onChange={(e) => {
            update('part', e.target.value);
          }}
        >
          <option value="">All parts</option>
          {activeParts.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Yard"
          value={yardSlug ?? ''}
          onChange={(e) => {
            update('yard', e.target.value);
          }}
        >
          <option value="">All yards</option>
          {yards.data?.map((y) => (
            <option key={y.id} value={y.slug}>
              {y.name}
            </option>
          ))}
        </SelectField>
        <div className="flex items-center gap-2 pb-2 text-sm">
          <input
            id="several"
            type="checkbox"
            className="h-4 w-4 accent-amber-600"
            checked={several}
            onChange={(e) => {
              update('several', e.target.checked ? '1' : '');
            }}
          />
          <label htmlFor="several">Only cars with several of my parts</label>
        </div>
        <div className="flex items-center gap-2 pb-2 text-sm">
          <input
            id="departed"
            type="checkbox"
            className="h-4 w-4 accent-amber-600"
            checked={includeDeparted}
            onChange={(e) => {
              update('departed', e.target.checked ? '1' : '');
            }}
          />
          <label htmlFor="departed">Include cars that have left</label>
        </div>
      </div>

      {matches.isPending ? (
        <Spinner label="Loading matches…" />
      ) : matches.isError ? (
        <FormError error={matches.error} />
      ) : (
        <>
          <p className="mb-3 text-sm text-stone-600" role="status">
            {matches.data.total === 0
              ? filtered
                ? 'No cars match these filters.'
                : 'No matches yet. We check the yards all day and email you when one turns up.'
              : `${countOf(matches.data.total, 'car')}${several ? ', most parts first' : ''}`}
          </p>
          <ul className="space-y-4" aria-label="Matching cars">
            {matches.data.items.map((m) => (
              <MatchCard key={m.id} match={m} />
            ))}
          </ul>
          {(pages > 1 || page > 1) && (
            <nav className="mt-6 flex items-center gap-4 text-sm" aria-label="Pages">
              <PageButton
                label="Previous"
                disabled={page <= 1}
                onClick={() => {
                  update('page', String(Math.min(page - 1, pages)));
                }}
              />
              <span>
                Page {page} of {pages}
              </span>
              <PageButton
                label="Next"
                disabled={page >= pages}
                onClick={() => {
                  update('page', String(page + 1));
                }}
              />
            </nav>
          )}
        </>
      )}
    </section>
  );
}

function PageButton(props: { label: string; disabled: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      className="rounded border border-stone-300 bg-white px-3 py-1 hover:bg-stone-100 disabled:opacity-50"
      disabled={props.disabled}
      onClick={() => {
        props.onClick();
        window.scrollTo({ top: 0 });
      }}
    >
      {props.label}
    </button>
  );
}
