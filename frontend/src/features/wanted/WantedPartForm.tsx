import { type SubmitEvent, useState } from 'react';

import type { LibraryPart } from '@/api/library';
import type { WantedPart, WantedPartCreate } from '@/api/wanted';
import { Field, FormError, SubmitButton } from '@/components/form';

import { CriterionEditor } from './CriterionEditor';
import {
  type CriterionDraft,
  draftFromCriterion,
  emptyDraft,
  isBlank,
  toCriterionIn,
} from './criterionDraft';
import { LibraryPicker } from './LibraryPicker';

const MAX_CRITERIA = 10; // mirrors the backend limit

interface Props {
  initial?: WantedPart;
  /** Start a new part from this library part. */
  from?: LibraryPart;
  submitLabel: string;
  busy: boolean;
  serverError: Error | null;
  onSubmit: (body: WantedPartCreate) => void;
}

export function WantedPartForm({ initial, from, submitLabel, busy, serverError, onSubmit }: Props) {
  const [name, setName] = useState(initial?.name ?? from?.name ?? '');
  const [notes, setNotes] = useState(initial?.notes ?? '');
  const [criteria, setCriteria] = useState<CriterionDraft[]>(
    initial ? initial.criteria.map(draftFromCriterion) : [emptyDraft()],
  );
  const [libraryId, setLibraryId] = useState(initial?.interchange_part?.id ?? from?.id ?? null);
  const [localError, setLocalError] = useState<Error | null>(null);

  function submit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    // With a library part, listing vehicles is optional, so ignore an untouched one.
    const filled = libraryId === null ? criteria : criteria.filter((c) => !isBlank(c));
    const converted = filled.map((c, i) => toCriterionIn(c, i + 1));
    const problem = converted.find((c): c is string => typeof c === 'string');
    if (problem !== undefined) {
      setLocalError(new Error(problem));
      return;
    }
    setLocalError(null);
    onSubmit({
      name: name.trim(),
      notes: notes.trim() || null,
      is_active: initial?.is_active ?? true,
      interchange_part_id: libraryId,
      criteria: converted.filter((c) => typeof c !== 'string'),
    });
  }

  return (
    <form className="space-y-5" onSubmit={submit}>
      <Field
        label="Part name"
        required
        maxLength={120}
        placeholder="e.g. 12-bolt rear end"
        value={name}
        onChange={(e) => {
          setName(e.target.value);
        }}
      />
      <label className="block">
        <span className="text-sm font-medium text-stone-700">Notes (optional)</span>
        <textarea
          className="mt-1 block w-full rounded-md border border-stone-300 px-3 py-2 shadow-sm focus:border-amber-500 focus:ring-2 focus:ring-amber-200 focus:outline-none"
          rows={2}
          maxLength={2000}
          placeholder="Gear ratio, color, condition…"
          value={notes}
          onChange={(e) => {
            setNotes(e.target.value);
          }}
        />
      </label>

      <LibraryPicker name={name} value={libraryId} drafts={criteria} onChange={setLibraryId} />

      <div className="space-y-3">
        <h2 className="text-sm font-semibold text-stone-800">
          {libraryId === null
            ? 'Donor vehicles it can come from'
            : 'Other donor vehicles (optional)'}
        </h2>
        {criteria.map((draft, i) => (
          <CriterionEditor
            key={draft.key}
            draft={draft}
            index={i}
            onChange={(next) => {
              setCriteria((all) => all.map((c) => (c.key === next.key ? next : c)));
            }}
            onRemove={
              criteria.length > 1 || libraryId !== null
                ? () => {
                    setCriteria((all) => all.filter((c) => c.key !== draft.key));
                  }
                : null
            }
          />
        ))}
        {criteria.length < MAX_CRITERIA && (
          <button
            type="button"
            className="rounded-md border border-stone-300 px-3 py-1.5 text-sm hover:bg-stone-100"
            onClick={() => {
              setCriteria((all) => [...all, emptyDraft()]);
            }}
          >
            + Add another vehicle
          </button>
        )}
      </div>

      <FormError error={localError ?? serverError} />
      <SubmitButton busy={busy}>{submitLabel}</SubmitButton>
    </form>
  );
}
