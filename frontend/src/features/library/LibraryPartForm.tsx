import { type SubmitEvent, useState } from 'react';

import type { LibraryPart, LibraryPartIn } from '@/api/library';
import { Field, FormError, SubmitButton } from '@/components/form';

import { draftFromFitment, emptyFitment, type FitmentDraft, toFitmentIn } from './fitmentDraft';
import { FitmentEditor } from './FitmentEditor';

const MAX_FITMENTS = 100; // mirrors the backend limit

interface Props {
  initial?: LibraryPart;
  busy: boolean;
  serverError: Error | null;
  onSubmit: (body: LibraryPartIn) => void;
}

export function LibraryPartForm({ initial, busy, serverError, onSubmit }: Props) {
  const [name, setName] = useState(initial?.name ?? '');
  const [partNumber, setPartNumber] = useState(initial?.part_number ?? '');
  const [castings, setCastings] = useState(initial?.casting_numbers ?? '');
  const [notes, setNotes] = useState(initial?.notes ?? '');
  const [fitments, setFitments] = useState<FitmentDraft[]>(
    initial ? initial.fitments.map(draftFromFitment) : [emptyFitment()],
  );
  const [isPublic, setIsPublic] = useState(initial?.is_public ?? false);
  const [localError, setLocalError] = useState<Error | null>(null);

  function submit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    const converted = fitments.map((f, i) => toFitmentIn(f, i + 1));
    const problem = converted.find((f): f is string => typeof f === 'string');
    if (problem !== undefined) {
      setLocalError(new Error(problem));
      return;
    }
    setLocalError(null);
    onSubmit({
      name: name.trim(),
      part_number: partNumber.trim() || null,
      casting_numbers: castings.trim() || null,
      notes: notes.trim() || null,
      is_public: isPublic,
      fitments: converted.filter((f) => typeof f !== 'string'),
    });
  }

  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field
        label="Part name"
        required
        maxLength={120}
        placeholder="e.g. Rear axle shaft, 5-lug"
        value={name}
        onChange={(e) => {
          setName(e.target.value);
        }}
      />
      <Field
        label="Part number (optional)"
        maxLength={60}
        value={partNumber}
        onChange={(e) => {
          setPartNumber(e.target.value);
        }}
      />
      <Field
        label="Casting numbers (optional)"
        hint="Cast or stamped into the metal. Separate several with a slash."
        maxLength={200}
        value={castings}
        onChange={(e) => {
          setCastings(e.target.value);
        }}
      />
      <Field
        label="Notes (optional)"
        maxLength={2000}
        value={notes}
        onChange={(e) => {
          setNotes(e.target.value);
        }}
      />

      <div className="space-y-3">
        <h2 className="text-sm font-semibold text-stone-800">Vehicles that carry this part</h2>
        <p className="text-sm text-stone-600">
          Every vehicle needs a source. The maker&apos;s own parts book is the best one: look for
          the same part number. Please don&apos;t copy from commercial interchange manuals or parts
          stores.
        </p>
        {fitments.map((draft, i) => (
          <FitmentEditor
            key={draft.key}
            draft={draft}
            index={i}
            onChange={(next) => {
              setFitments((all) => all.map((f) => (f.key === next.key ? next : f)));
            }}
            onRemove={
              fitments.length > 1
                ? () => {
                    setFitments((all) => all.filter((f) => f.key !== draft.key));
                  }
                : null
            }
          />
        ))}
        {fitments.length < MAX_FITMENTS && (
          <button
            type="button"
            className="rounded-md border border-stone-300 px-3 py-1.5 text-sm hover:bg-stone-100"
            onClick={() => {
              setFitments((all) => [...all, emptyFitment(all.at(-1))]);
            }}
          >
            + Add another vehicle
          </button>
        )}
      </div>

      <div className="rounded-lg border border-stone-200 bg-white p-4">
        <div className="flex items-start gap-2">
          <input
            id="library-share"
            type="checkbox"
            className="mt-1"
            aria-describedby="library-share-help"
            checked={isPublic}
            onChange={(e) => {
              setIsPublic(e.target.checked);
            }}
          />
          <label htmlFor="library-share" className="font-medium">
            Share with other users
          </label>
        </div>
        <p id="library-share-help" className="mt-1 text-sm text-stone-600">
          Everyone can then see it, get matches from it, and say whether each vehicle fits. Your
          name isn&apos;t shown, but your notes and sources are, so leave out personal details.
        </p>
      </div>

      <FormError error={localError ?? serverError} />
      <SubmitButton busy={busy}>Save to library</SubmitButton>
    </form>
  );
}
