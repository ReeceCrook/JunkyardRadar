import type { ReactNode } from 'react';
import { Link } from 'react-router';

import { useMatches } from '@/api/matches';
import { useWantedParts } from '@/api/wanted';
import { useYardsWithMatches } from '@/api/yards';
import { FormError } from '@/components/form';
import { PageHeading } from '@/components/PageHeading';
import { Spinner } from '@/components/Spinner';
import { countOf, formatMiles } from '@/features/matches/format';
import { MatchCard } from '@/features/matches/MatchCard';

const LATEST = 5;

export function DashboardPage() {
  const parts = useWantedParts();
  const latest = useMatches({ limit: LATEST });
  const { yards, totalMatches, severalMatches, isPending, error } = useYardsWithMatches();

  const problem = parts.error ?? latest.error ?? error;
  const loading = parts.isPending || latest.isPending || isPending;

  return (
    <section>
      <PageHeading className="mb-6">Dashboard</PageHeading>
      {problem ? (
        <FormError error={problem} />
      ) : loading || !parts.data || !latest.data || !yards ? (
        <Spinner label="Checking the yards…" />
      ) : (
        <>
          <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat to="/matches" label="Matching cars" value={totalMatches ?? 0} />
            <Stat
              to="/matches?several=1"
              label="Cars with several of your parts"
              value={severalMatches ?? 0}
            />
            <Stat
              to="/wanted"
              label="Parts you're watching for"
              value={parts.data.filter((p) => p.is_active).length}
            />
            <Stat to="/map" label="Yards in range" value={yards.length} />
          </dl>

          <div className="mt-8 grid gap-8 md:grid-cols-[1fr_20rem]">
            <Panel title="Latest matches" link={{ to: '/matches', label: 'See all matches' }}>
              {latest.data.items.length > 0 ? (
                <ul className="space-y-4" aria-label="Latest matches">
                  {latest.data.items.map((m) => (
                    <MatchCard key={m.id} match={m} />
                  ))}
                </ul>
              ) : (
                <div className="rounded-lg border border-dashed border-stone-300 p-8 text-center text-stone-600">
                  {parts.data.length === 0 ? (
                    <>
                      <p>Tell us what you&apos;re hunting for and we&apos;ll watch the yards.</p>
                      <Link to="/wanted/new" className="mt-3 inline-block text-amber-700 underline">
                        Add your first part
                      </Link>
                    </>
                  ) : (
                    <p>Nothing yet. We&apos;ll email you when a matching car turns up.</p>
                  )}
                </div>
              )}
            </Panel>
            <Panel title="Nearest yards" link={{ to: '/map', label: 'Open the map' }}>
              {yards.length > 0 ? (
                <ul className="divide-y divide-stone-200 text-sm" aria-label="Nearest yards">
                  {yards.slice(0, LATEST).map((yard) => (
                    <li key={yard.id} className="py-2">
                      <p className="font-medium">{yard.name}</p>
                      <p className="text-stone-600">
                        {formatMiles(yard.distance_miles)} ·{' '}
                        {countOf(yard.matchCount, 'match', 'matches')}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-stone-600">
                  None in range.{' '}
                  <Link to="/settings" className="text-amber-700 underline">
                    Widen your radius
                  </Link>
                </p>
              )}
            </Panel>
          </div>
        </>
      )}
    </section>
  );
}

function Stat({ to, label, value }: { to: string; label: string; value: number }) {
  return (
    <div className="relative rounded-lg border border-stone-200 bg-white p-4 shadow-sm hover:border-amber-500">
      <dt className="text-sm text-stone-600">
        {/* The link covers the whole tile. */}
        <Link to={to} className="after:absolute after:inset-0">
          {label}
        </Link>
      </dt>
      <dd className="text-3xl font-bold">{value.toLocaleString('en-US')}</dd>
    </div>
  );
}

interface PanelProps {
  title: string;
  link: { to: string; label: string };
  children: ReactNode;
}

function Panel({ title, link, children }: PanelProps) {
  return (
    <div>
      <div className="mb-3 flex items-baseline justify-between">
        <h2 className="text-lg font-semibold">{title}</h2>
        <Link to={link.to} className="text-sm text-amber-700 underline">
          {link.label}
        </Link>
      </div>
      {children}
    </div>
  );
}
