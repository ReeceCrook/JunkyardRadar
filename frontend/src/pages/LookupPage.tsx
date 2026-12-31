import { type SubmitEvent, useState } from 'react';
import { Link, useSearchParams } from 'react-router';

import { type NumberMatch, useNumberLookup } from '@/api/library';
import { useWantedParts } from '@/api/wanted';
import { Field, FormError, SubmitButton } from '@/components/form';
import { PageHeading } from '@/components/PageHeading';
import { Spinner } from '@/components/Spinner';
import { ConfidenceBadge } from '@/features/library/FitDetails';
import { FitmentList } from '@/features/library/FitmentList';
import { countOf } from '@/features/matches/format';

/** Reverse lookup: from a number on a part to every car it came from. */
export function LookupPage() {
  // In the URL, so a result can be bookmarked and Back works.
  const [params, setParams] = useSearchParams();
  const number = (params.get('number') ?? '').trim();
  return (
    <section className="max-w-3xl">
      <PageHeading>Look up a number</PageHeading>
      <p className="mt-1 mb-4 text-stone-600">
        Enter the number off a casting, a tag or a parts book to see every car the part came from.
      </p>
      <LookupForm
        key={number} // follow Back and Forward
        initial={number}
        onSubmit={(next) => {
          setParams({ number: next });
        }}
      />
      {number !== '' && <Results number={number} />}
    </section>
  );
}

function LookupForm(props: { initial: string; onSubmit: (number: string) => void }) {
  const [typed, setTyped] = useState(props.initial);
  return (
    <form
      className="space-y-3"
      onSubmit={(e: SubmitEvent<HTMLFormElement>) => {
        e.preventDefault();
        if (typed.trim() !== '') props.onSubmit(typed.trim());
      }}
    >
      <Field
        label="Part, casting or tag number"
        hint="The whole number. Spaces, dashes and capitals don’t matter."
        required
        maxLength={60}
        autoComplete="off"
        autoCapitalize="characters"
        value={typed}
        onChange={(e) => {
          setTyped(e.target.value);
        }}
      />
      <SubmitButton busy={false}>Look it up</SubmitButton>
    </form>
  );
}

function Results({ number }: { number: string }) {
  const lookup = useNumberLookup(number);
  return (
    <div className="mt-6">
      {lookup.isPending ? (
        <Spinner label="Looking it up…" />
      ) : lookup.isError ? (
        <FormError error={lookup.error} />
      ) : lookup.data.length === 0 ? (
        <NoMatch number={number} />
      ) : (
        <>
          <p className="mb-3 text-sm text-stone-600" role="status">
            {countOf(lookup.data.length, 'part')} with the number {number}
          </p>
          <ul className="space-y-4" aria-label="Parts with this number">
            {lookup.data.map((m) => (
              <NumberMatchCard key={m.part.id} match={m} />
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function NoMatch({ number }: { number: string }) {
  return (
    <div className="rounded-lg border border-dashed border-stone-300 p-6 text-stone-700">
      <p className="font-medium" role="status">
        {number} isn&apos;t in the part library.
      </p>
      <p className="mt-2 text-sm">
        That doesn&apos;t mean it fits nothing, only that no one has recorded it. Two things to try:
      </p>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
        <li>Check each digit against the part. We never guess from a number that&apos;s close.</li>
        <li>
          The number cast into a part is often not its parts-book number. Look for a tag or a
          stamped number too.
        </li>
      </ul>
      <p className="mt-3 text-sm">
        <Link to="/library" className="text-amber-700 underline">
          Search the library by part or car
        </Link>
      </p>
    </div>
  );
}

function NumberMatchCard({ match }: { match: NumberMatch }) {
  const { part, vehicles } = match;
  const wanted = useWantedParts();
  const watching = wanted.data?.find((w) => w.interchange_part?.id === part.id);
  return (
    <li className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
      <h2 className="text-lg font-semibold">{part.name}</h2>
      <p className="text-sm text-stone-600">
        {match.matched_on === 'part_number' ? 'Part number' : 'Casting number'}{' '}
        {match.matched_number}
        {!part.is_shared && (part.is_mine ? ' · Added by you' : ' · Shared by a user')}
      </p>
      {match.other_numbers.length > 0 && (
        <p className="mt-1 text-sm text-stone-600">
          Listed together with {match.other_numbers.join(' and ')}, usually the other side of the
          car.
        </p>
      )}
      {match.matched_on === 'casting_number' && (
        <p className="mt-2 rounded bg-orange-50 px-3 py-2 text-sm text-orange-900">
          One casting can be machined into several different parts. Compare it with yours
          {part.part_number && `, or look for part number ${part.part_number}`} before you buy.
        </p>
      )}
      {part.notes && <p className="mt-1 text-sm text-stone-600">{part.notes}</p>}
      <h3 className="mt-3 text-sm font-semibold">Cars it came from</h3>
      <ul className="mt-1 space-y-1 text-sm" aria-label={`Cars with ${part.name}`}>
        {vehicles.map((v) => (
          <li key={`${v.summary} ${v.confidence}`} className="flex flex-wrap items-baseline gap-2">
            {v.summary}
            <ConfidenceBadge confidence={v.confidence} />
          </li>
        ))}
      </ul>
      <p className="mt-1 text-sm text-stone-600">
        These are the cars recorded so far. A year or model that isn&apos;t listed may just not have
        been checked yet.
      </p>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-medium text-amber-700">
          Sources, and what to check on the car
        </summary>
        <div className="mt-2 border-l-2 border-stone-200 pl-3">
          <FitmentList
            fitments={part.fitments}
            label={`Sources for ${part.name}`}
            votes={part.is_public ? { partId: part.id, canVote: !part.is_mine } : undefined}
          />
        </div>
      </details>
      <p className="mt-3 text-sm">
        {watching ? (
          <Link to={`/wanted/${String(watching.id)}`} className="text-amber-700 underline">
            On your wanted list{watching.is_active ? '' : ' (paused)'}
          </Link>
        ) : (
          <Link
            to={`/wanted/new?library=${String(part.id)}`}
            className="inline-block rounded-md bg-amber-600 px-3 py-1.5 font-medium text-white hover:bg-amber-700"
          >
            Watch the yards for these cars
          </Link>
        )}
      </p>
    </li>
  );
}
