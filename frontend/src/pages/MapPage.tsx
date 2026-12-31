import { lazy, Suspense, useState } from 'react';
import { Link } from 'react-router';

import { useMe } from '@/api/me';
import { useYardsWithMatches } from '@/api/yards';
import { FormError } from '@/components/form';
import { PageHeading } from '@/components/PageHeading';
import { Spinner } from '@/components/Spinner';
import { countOf, formatMiles } from '@/features/matches/format';

// Leaflet is large and only needed here.
const YardMap = lazy(() => import('@/features/map/YardMap'));

export function MapPage() {
  const { data: user } = useMe();
  const { isPending, error, yards } = useYardsWithMatches();
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const home =
    user && user.home_lat !== null && user.home_lng !== null
      ? { lat: user.home_lat, lng: user.home_lng }
      : null;

  return (
    <section>
      <PageHeading>Map</PageHeading>
      {user && (
        <p className="mt-1 mb-4 text-sm text-stone-600">
          Yards within {user.search_radius_miles} miles of home. The number on each is how many cars
          there match your wanted list.{' '}
          <Link to="/settings" className="text-amber-700 underline">
            Change your radius
          </Link>
        </p>
      )}
      {error ? (
        <FormError error={error} />
      ) : isPending || !yards || !user || !home ? (
        <Spinner label="Loading yards…" />
      ) : (
        <div className="grid gap-4 md:grid-cols-[1fr_20rem]">
          <Suspense fallback={<Spinner label="Loading the map…" />}>
            <YardMap
              home={home}
              radiusMiles={user.search_radius_miles}
              yards={yards}
              selectedId={selectedId}
              onSelect={setSelectedId}
            />
          </Suspense>
          {yards.length === 0 ? (
            <p className="text-stone-600">No yards in range yet. Try a wider radius.</p>
          ) : (
            <ul className="space-y-2" aria-label="Yards">
              {yards.map((yard) => {
                const selected = yard.id === selectedId;
                return (
                  <li
                    key={yard.id}
                    className={`rounded-lg border bg-white p-3 ${selected ? 'border-stone-900 ring-1 ring-stone-900' : 'border-stone-200'}`}
                  >
                    <button
                      type="button"
                      aria-pressed={selected}
                      className="text-left font-semibold hover:underline"
                      onClick={() => {
                        setSelectedId(yard.id);
                      }}
                    >
                      {yard.name}
                    </button>
                    <p className="text-sm text-stone-600">
                      {yard.city}, {yard.state} · {formatMiles(yard.distance_miles)} ·{' '}
                      {countOf(yard.active_vehicle_count, 'car')}
                    </p>
                    {yard.matchCount > 0 ? (
                      <Link
                        to={`/matches?yard=${encodeURIComponent(yard.slug)}`}
                        className="text-sm text-amber-700 underline"
                      >
                        {countOf(yard.matchCount, 'match', 'matches')}
                      </Link>
                    ) : (
                      <p className="text-sm text-stone-500">No matches</p>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
