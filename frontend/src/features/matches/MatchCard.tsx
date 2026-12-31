import { Link } from 'react-router';

import type { Match } from '@/api/matches';
import { FitDetails } from '@/features/library/FitDetails';

import { arrivalDay, formatDay, formatMiles, spotInYard, vehicleName } from './format';

export function MatchCard({ match }: { match: Match }) {
  const { vehicle, yard, parts } = match;
  const details = [
    vehicle.color?.toLowerCase(),
    vehicle.body_style,
    spotInYard(vehicle),
    `Stock number ${vehicle.external_id}`,
  ].filter(Boolean);
  const place = [`${yard.city}, ${yard.state}`, formatMiles(yard.distance_miles)].filter(Boolean);

  return (
    <li className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h3 className="text-lg font-semibold">{vehicleName(vehicle)}</h3>
        {match.is_new && !vehicle.removed_at && (
          <span className="mr-auto rounded-full bg-amber-500 px-2 py-0.5 text-xs font-semibold">
            New
          </span>
        )}
        {vehicle.removed_at ? (
          <span className="rounded bg-stone-200 px-2 py-0.5 text-xs font-medium text-stone-700">
            Left {formatDay(vehicle.removed_at)}
          </span>
        ) : (
          <span className="text-sm text-stone-500">Arrived {arrivalDay(vehicle)}</span>
        )}
      </div>
      <p className="text-sm">
        <Link
          to={`/matches?yard=${encodeURIComponent(yard.slug)}`}
          className="font-medium text-amber-700 hover:underline"
        >
          {yard.name}
        </Link>
        <span className="text-stone-600"> · {place.join(' · ')}</span>
      </p>
      <p className="mt-1 text-sm text-stone-600">{details.join(' · ')}</p>
      {parts.length > 1 && (
        <p className="mt-3 text-sm font-semibold text-green-800">
          Could supply {parts.length} of your parts
        </p>
      )}
      <ul className="mt-2 flex flex-wrap gap-2 text-sm" aria-label="Wanted parts">
        {parts.map((part) => (
          <li key={part.id} className="rounded bg-amber-100 px-2 py-0.5 text-amber-900">
            {part.name}
            {part.unconfirmed && <span> (check body style or engine)</span>}
          </li>
        ))}
      </ul>
      {parts.map(
        (part) =>
          part.fit && (
            <div key={part.id} className="mt-3 border-l-2 border-amber-300 pl-3 text-sm">
              <p className="font-medium">
                {part.listed
                  ? `The part library also lists this car for ${part.name}`
                  : `Not a car you listed: the part library says it carries the same ${part.name}`}
                {part.fit.part_name !== part.name && ` (${part.fit.part_name})`}
              </p>
              <FitDetails fit={part.fit} />
            </div>
          ),
      )}
    </li>
  );
}
