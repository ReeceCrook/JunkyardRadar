import { useState } from 'react';
import { Link } from 'react-router';

import { type LibraryPart, useDeleteLibraryPart, useLibrary } from '@/api/library';
import { Field, FormError } from '@/components/form';
import { PageHeading } from '@/components/PageHeading';
import { Spinner } from '@/components/Spinner';
import { searchLibrary } from '@/features/library/fitmentDraft';
import { FitmentList } from '@/features/library/FitmentList';

const PAGE = 20;
const MANY_FITMENTS = 6;

export function LibraryPage() {
  const library = useLibrary();
  return (
    <section>
      <div className="mb-2 flex items-center justify-between gap-4">
        <PageHeading>Part library</PageHeading>
        <Link
          to="/library/new"
          className="rounded-md bg-amber-600 px-4 py-2 font-medium text-white hover:bg-amber-700"
        >
          Add to library
        </Link>
      </div>
      <p className="mb-6 max-w-2xl text-stone-600">
        Which vehicles carry the same part, and who says so. Choose a library part on your wanted
        list and we&apos;ll watch for all of them.
      </p>
      {library.isPending ? (
        <Spinner label="Loading the library…" />
      ) : library.isError ? (
        <FormError error={library.error} />
      ) : library.data.length === 0 ? (
        <p className="rounded-lg border border-dashed border-stone-300 p-8 text-center text-stone-600">
          The library is empty. Add a part when you have a source for what it fits, such as a
          factory parts book.
        </p>
      ) : (
        <SearchableParts parts={library.data} />
      )}
    </section>
  );
}

function SearchableParts({ parts }: { parts: LibraryPart[] }) {
  const [search, setSearch] = useState('');
  const [shown, setShown] = useState(PAGE);
  const found = searchLibrary(parts, search);
  return (
    <div className="space-y-4">
      <Field
        label="Search by part, number or vehicle"
        type="search"
        placeholder="e.g. rear axle dart 1973"
        value={search}
        onChange={(e) => {
          setSearch(e.target.value);
          setShown(PAGE);
        }}
      />
      <p className="text-sm text-stone-600" role="status">
        {found.length === 1 ? '1 part' : `${String(found.length)} parts`}
      </p>
      <ul className="space-y-4" aria-label="Library parts">
        {found.slice(0, shown).map((part) => (
          <LibraryCard key={part.id} part={part} />
        ))}
      </ul>
      {found.length > shown && (
        <button
          type="button"
          className="rounded-md border border-stone-300 px-3 py-1.5 text-sm hover:bg-stone-100"
          onClick={() => {
            setShown((n) => n + PAGE);
          }}
        >
          Show more
        </button>
      )}
    </div>
  );
}

/** "Fits 9 models, 1972–1974" */
function vehicleCount({ fitments }: LibraryPart): string {
  const models = new Set(fitments.map((f) => f.model?.id)).size;
  const from = Math.min(...fitments.map((f) => f.year_start));
  const to = Math.max(...fitments.map((f) => f.year_end));
  const years = from === to ? String(from) : `${String(from)}–${String(to)}`;
  return `Fits ${String(models)} ${models === 1 ? 'model' : 'models'}, ${years}`;
}

function LibraryCard({ part }: { part: LibraryPart }) {
  const remove = useDeleteLibraryPart();
  const fitments = (
    <FitmentList
      fitments={part.fitments}
      label={`Vehicles with ${part.name}`}
      votes={part.is_public ? { partId: part.id, canVote: !part.is_mine } : undefined}
    />
  );
  return (
    <li className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">{part.name}</h2>
          {part.part_number && (
            <p className="text-sm text-stone-600">Part number {part.part_number}</p>
          )}
          {part.notes && <p className="text-sm text-stone-600">{part.notes}</p>}
        </div>
        {!part.is_mine ? (
          <span className="text-sm text-stone-500">
            {part.is_sample ? 'Sample' : part.is_shared ? 'Shared library' : 'Shared by a user'}
          </span>
        ) : (
          <div className="flex gap-3 text-sm">
            {part.is_public && <span className="text-stone-500">You share this</span>}
            <Link to={`/library/${String(part.id)}`} className="text-amber-700 underline">
              Edit
            </Link>
            <button
              type="button"
              className="text-red-700 underline disabled:opacity-50"
              disabled={remove.isPending}
              onClick={() => {
                if (
                  window.confirm(
                    part.is_public
                      ? `Delete "${part.name}"? Other users will stop getting matches from it.`
                      : `Remove "${part.name}" from your library?`,
                  )
                ) {
                  remove.mutate(part.id);
                }
              }}
            >
              Delete
            </button>
          </div>
        )}
      </div>
      {part.fitments.length > MANY_FITMENTS ? (
        <details>
          <summary className="cursor-pointer text-sm font-medium text-amber-700">
            {vehicleCount(part)}
          </summary>
          <div className="mt-3">{fitments}</div>
        </details>
      ) : (
        fitments
      )}
      <FormError error={remove.error} />
    </li>
  );
}
