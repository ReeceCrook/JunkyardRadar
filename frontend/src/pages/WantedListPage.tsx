import { Link } from 'react-router';

import type { LibraryPart } from '@/api/library';
import {
  type Criterion,
  useDeleteWantedPart,
  useUpdateWantedPart,
  useWantedParts,
  type WantedPart,
} from '@/api/wanted';
import { FormError } from '@/components/form';
import { PageHeading } from '@/components/PageHeading';
import { Spinner } from '@/components/Spinner';
import { MANY_FITMENTS, vehicleCount } from '@/features/library/fitmentDraft';
import { FitmentList } from '@/features/library/FitmentList';

const MAX_COVERS_SHOWN = 6;

export function WantedListPage() {
  const parts = useWantedParts();

  return (
    <section>
      <div className="mb-6 flex items-center justify-between gap-4">
        <PageHeading>Wanted list</PageHeading>
        <Link
          to="/wanted/new"
          className="rounded-md bg-amber-600 px-4 py-2 font-medium text-white hover:bg-amber-700"
        >
          Add a part
        </Link>
      </div>

      {parts.isPending ? (
        <Spinner label="Loading your wanted list…" />
      ) : parts.isError ? (
        <FormError error={parts.error} />
      ) : parts.data.length === 0 ? (
        <EmptyState />
      ) : (
        <ul className="space-y-4">
          {parts.data.map((part) => (
            <WantedPartCard key={part.id} part={part} />
          ))}
        </ul>
      )}
    </section>
  );
}

function EmptyState() {
  return (
    <div className="rounded-lg border border-dashed border-stone-300 p-8 text-center">
      <p className="text-stone-600">
        Nothing on your list yet. Add a part and the donor cars it can come from, and we&apos;ll
        watch the yards for you.
      </p>
      <Link to="/wanted/new" className="mt-3 inline-block text-amber-700 underline">
        Add your first part
      </Link>
    </div>
  );
}

function WantedPartCard({ part }: { part: WantedPart }) {
  const update = useUpdateWantedPart(part.id);
  const remove = useDeleteWantedPart();

  return (
    <li className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">
            {part.name}
            {!part.is_active && (
              <span className="ml-2 rounded bg-stone-200 px-2 py-0.5 align-middle text-xs font-medium text-stone-700">
                Paused
              </span>
            )}
          </h2>
          {part.notes && <p className="text-sm text-stone-600">{part.notes}</p>}
        </div>
        <div className="flex gap-3 text-sm">
          <Link to={`/wanted/${String(part.id)}`} className="text-amber-700 underline">
            Edit
          </Link>
          <button
            type="button"
            className="text-stone-700 underline disabled:opacity-50"
            disabled={update.isPending}
            onClick={() => {
              update.mutate({ is_active: !part.is_active });
            }}
          >
            {part.is_active ? 'Pause' : 'Resume'}
          </button>
          <button
            type="button"
            className="text-red-700 underline disabled:opacity-50"
            disabled={remove.isPending}
            onClick={() => {
              if (window.confirm(`Remove "${part.name}" from your wanted list?`)) {
                remove.mutate(part.id);
              }
            }}
          >
            Delete
          </button>
        </div>
      </div>
      <ul className="mt-3 space-y-2">
        {part.criteria.map((c) => (
          <CriterionLine key={c.id} criterion={c} />
        ))}
      </ul>
      {part.interchange_part && <LibraryLine linked={part.interchange_part} />}
      <FormError error={update.error ?? remove.error} />
    </li>
  );
}

function LibraryLine({ linked }: { linked: LibraryPart }) {
  if (linked.is_retired) {
    return (
      <p className="mt-2 text-sm text-amber-800">
        “{linked.name}” is no longer in the part library or no longer shared, so it no longer adds
        any vehicles.
      </p>
    );
  }
  return (
    <details className="mt-2 text-sm">
      <summary className="cursor-pointer">
        <span className="font-medium">Same part in other vehicles: {linked.name}</span>
        <span className="text-stone-500">
          {' '}
          ·{' '}
          {linked.fitments.length > MANY_FITMENTS
            ? vehicleCount(linked)
            : linked.fitments.map((f) => f.summary).join('; ')}
        </span>
      </summary>
      <div className="mt-2 border-l-2 border-stone-200 pl-3">
        <FitmentList fitments={linked.fitments} label={`Vehicles with ${linked.name}`} />
      </div>
    </details>
  );
}

function CriterionLine({ criterion }: { criterion: Criterion }) {
  const shown = criterion.covers.slice(0, MAX_COVERS_SHOWN);
  const more = criterion.covers.length - shown.length;
  return (
    <li className="text-sm">
      <span className="font-medium">{criterion.summary}</span>
      {criterion.platform && shown.length > 0 && (
        <span className="text-stone-500">
          {' '}
          · {shown.map((c) => c.model).join(', ')}
          {more > 0 && ` +${String(more)} more`}
        </span>
      )}
    </li>
  );
}
