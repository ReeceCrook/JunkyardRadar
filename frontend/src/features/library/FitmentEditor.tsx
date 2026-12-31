import { formatYears, useBodyStyles, useMakes, useModels } from '@/api/catalog';
import type { SourceKind } from '@/api/library';
import { Field, SelectField } from '@/components/form';

import { SOURCE_KINDS } from './confidence';
import type { FitmentDraft } from './fitmentDraft';

interface Props {
  draft: FitmentDraft;
  index: number;
  onChange: (draft: FitmentDraft) => void;
  onRemove: (() => void) | null;
}

const toId = (value: string) => (value === '' ? null : Number(value));
const digits = (value: string) => value.replace(/\D/g, '');

export function FitmentEditor({ draft, index, onChange, onRemove }: Props) {
  const makes = useMakes();
  const models = useModels(draft.makeId);
  const bodyStyles = useBodyStyles();
  const set = (patch: Partial<FitmentDraft>) => {
    onChange({ ...draft, ...patch });
  };

  return (
    <fieldset className="rounded-lg border border-stone-200 bg-white p-4">
      <legend className="px-1 text-sm font-semibold text-stone-800">Vehicle {index + 1}</legend>
      <div className="grid gap-3 sm:grid-cols-2">
        <SelectField
          label="Make"
          value={draft.makeId ?? ''}
          onChange={(e) => {
            set({ makeId: toId(e.target.value), modelId: null });
          }}
        >
          <option value="">Choose a make…</option>
          {makes.data?.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Model"
          value={draft.modelId ?? ''}
          disabled={draft.makeId === null}
          onChange={(e) => {
            set({ modelId: toId(e.target.value) });
          }}
        >
          <option value="">Choose a model…</option>
          {models.data?.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name} ({formatYears(m.year_start, m.year_end)})
            </option>
          ))}
        </SelectField>
        <div className="flex gap-3">
          {/* Not prefilled from the catalog: the whole production run is rarely what fits. */}
          <div className="w-28">
            <Field
              label="From year"
              inputMode="numeric"
              maxLength={4}
              value={draft.yearStart}
              onChange={(e) => {
                set({ yearStart: digits(e.target.value) });
              }}
            />
          </div>
          <div className="w-28">
            <Field
              label="To year"
              inputMode="numeric"
              maxLength={4}
              value={draft.yearEnd}
              onChange={(e) => {
                set({ yearEnd: digits(e.target.value) });
              }}
            />
          </div>
        </div>
        <SelectField
          label="Body style (optional)"
          value={draft.bodyStyleId ?? ''}
          onChange={(e) => {
            set({ bodyStyleId: toId(e.target.value) });
          }}
        >
          <option value="">Any body style</option>
          {bodyStyles.data?.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="How do you know it fits?"
          className="sm:col-span-2"
          value={draft.sourceKind}
          onChange={(e) => {
            set({ sourceKind: e.target.value as SourceKind | '' });
          }}
        >
          <option value="">Choose one…</option>
          {SOURCE_KINDS.map(([kind, label]) => (
            <option key={kind} value={kind}>
              {label}
            </option>
          ))}
        </SelectField>
        <Field
          label="Source"
          maxLength={300}
          placeholder="Book, years and page, or who and when"
          value={draft.source}
          onChange={(e) => {
            set({ source: e.target.value });
          }}
        />
        <Field
          label="Link (optional)"
          type="url"
          maxLength={500}
          placeholder="https://"
          value={draft.sourceUrl}
          onChange={(e) => {
            set({ sourceUrl: e.target.value });
          }}
        />
        <div className="sm:col-span-2">
          <Field
            label="What to check on the car (optional)"
            maxLength={300}
            placeholder="e.g. gear ratio, lug count, 2WD or 4WD, engine"
            hint="Yard listings don't mention these, so you'll be reminded when a car turns up."
            value={draft.checkNote}
            onChange={(e) => {
              set({ checkNote: e.target.value });
            }}
          />
        </div>
      </div>
      {onRemove && (
        <button type="button" className="mt-3 text-sm text-red-700 underline" onClick={onRemove}>
          Remove vehicle {index + 1}
        </button>
      )}
    </fieldset>
  );
}
