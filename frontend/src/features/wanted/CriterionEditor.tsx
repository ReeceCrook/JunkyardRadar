import { useId } from 'react';

import { formatYears, useBodyStyles, useMakes, useModels, usePlatforms } from '@/api/catalog';
import { Field, SelectField } from '@/components/form';

import { type CriterionDraft, membersInRange, spanToYears } from './criterionDraft';

interface Props {
  draft: CriterionDraft;
  index: number;
  onChange: (draft: CriterionDraft) => void;
  onRemove: (() => void) | null;
}

const MODES = [
  ['platform', 'By platform'],
  ['make', 'By make & model'],
] as const;

function toId(value: string): number | null {
  return value === '' ? null : Number(value);
}

function digits(value: string): string {
  return value.replace(/\D/g, '');
}

export function CriterionEditor({ draft, index, onChange, onRemove }: Props) {
  const platforms = usePlatforms();
  const makes = useMakes();
  const models = useModels(draft.mode === 'make' ? draft.makeId : null);
  const bodyStyles = useBodyStyles();
  const radioName = useId();

  const set = (patch: Partial<CriterionDraft>) => {
    onChange({ ...draft, ...patch });
  };
  // Prefill years from the catalog the first time a platform/model is picked.
  const withSpan = (start: number | null, end: number | null, patch: Partial<CriterionDraft>) => {
    if (draft.yearStart !== '' || draft.yearEnd !== '') return patch;
    const [yearStart, yearEnd] = spanToYears(start, end);
    return { ...patch, yearStart, yearEnd };
  };

  const platform = platforms.data?.find((p) => p.id === draft.platformId);
  const make = makes.data?.find((m) => m.id === draft.makeId);
  const model = models.data?.find((m) => m.id === draft.modelId);
  const groups = [...new Set(platforms.data?.map((p) => p.manufacturer_group))];
  const yearsValid = /^\d{4}$/.test(draft.yearStart) && /^\d{4}$/.test(draft.yearEnd);

  let preview: string[] | null = null;
  let warning: string | null = null;
  if (draft.mode === 'platform' && platform && yearsValid) {
    preview = membersInRange(platform, Number(draft.yearStart), Number(draft.yearEnd)).map(
      (m) => `${m.label} ${m.from === m.to ? String(m.from) : `${String(m.from)}–${String(m.to)}`}`,
    );
  } else if (draft.mode === 'make' && make) {
    preview = model
      ? [`${make.name} ${model.name} (built ${formatYears(model.year_start, model.year_end)})`]
      : [`Any ${make.name} model`];
    // Catch impossible years before saving. (The server also knows about production gaps,
    // like the Camaro's 2003–2009 hiatus, and will say so on save.)
    if (model && yearsValid && model.year_start !== null) {
      const outside =
        Number(draft.yearEnd) < model.year_start ||
        (model.year_end !== null && Number(draft.yearStart) > model.year_end);
      if (outside) warning = `The ${model.name} wasn't built in those years`;
    }
  }
  if (draft.mode === 'platform' && preview?.length === 0) {
    warning = 'Nothing was built on this platform in those years';
  }

  return (
    <fieldset className="rounded-lg border border-stone-200 bg-white p-4">
      <legend className="px-1 text-sm font-semibold text-stone-800">Vehicle {index + 1}</legend>

      <div className="mb-3 flex gap-4 text-sm" role="radiogroup" aria-label="Choose by">
        {MODES.map(([mode, label]) => (
          <label key={mode} className="flex items-center gap-1.5">
            <input
              type="radio"
              name={radioName}
              checked={draft.mode === mode}
              onChange={() => {
                set({ mode, platformId: null, makeId: null, modelId: null });
              }}
            />
            {label}
          </label>
        ))}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        {draft.mode === 'platform' ? (
          <SelectField
            label="Platform"
            className="sm:col-span-2"
            value={draft.platformId ?? ''}
            onChange={(e) => {
              const p = platforms.data?.find((x) => x.id === Number(e.target.value));
              set(
                withSpan(p?.year_start ?? null, p?.year_end ?? null, {
                  platformId: toId(e.target.value),
                }),
              );
            }}
          >
            <option value="">Choose a platform…</option>
            {groups.map((group) => (
              <optgroup key={group} label={group}>
                {platforms.data
                  ?.filter((p) => p.manufacturer_group === group)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({formatYears(p.year_start, p.year_end)})
                    </option>
                  ))}
              </optgroup>
            ))}
          </SelectField>
        ) : (
          <>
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
                const m = models.data?.find((x) => x.id === Number(e.target.value));
                set(
                  withSpan(m?.year_start ?? null, m?.year_end ?? null, {
                    modelId: toId(e.target.value),
                  }),
                );
              }}
            >
              <option value="">Any model</option>
              {models.data?.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} ({formatYears(m.year_start, m.year_end)})
                </option>
              ))}
            </SelectField>
          </>
        )}

        <div className="flex gap-3">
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
      </div>

      {preview !== null && (
        <div className="mt-3 rounded-md bg-stone-50 px-3 py-2 text-sm" aria-live="polite">
          {warning !== null ? (
            <span className="text-amber-800">⚠ {warning}</span>
          ) : (
            <>
              <span className="font-medium text-stone-700">Matches: </span>
              <span className="text-stone-600">{preview.join(', ')}</span>
            </>
          )}
        </div>
      )}

      {onRemove && (
        <button type="button" className="mt-3 text-sm text-red-700 underline" onClick={onRemove}>
          Remove vehicle {index + 1}
        </button>
      )}
    </fieldset>
  );
}
