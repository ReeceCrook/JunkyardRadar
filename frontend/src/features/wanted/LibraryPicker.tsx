import { Link } from 'react-router';

import { useLibrary } from '@/api/library';
import { FormError, SelectField } from '@/components/form';
import { partsFitting } from '@/features/library/fitmentDraft';
import { FitmentList } from '@/features/library/FitmentList';

import type { CriterionDraft } from './criterionDraft';

interface Props {
  value: number | null;
  /** The vehicles picked so far, to suggest library parts that fit them. */
  drafts: CriterionDraft[];
  onChange: (id: number | null) => void;
}

/** Link the wanted part to a library part, to match every vehicle that carries it. */
export function LibraryPicker({ value, drafts, onChange }: Props) {
  const library = useLibrary();
  const parts = library.data ?? [];
  const chosen = parts.find((p) => p.id === value);
  const suggested = partsFitting(parts, drafts).filter((p) => p.id !== value);

  return (
    <div className="space-y-3 rounded-lg border border-stone-200 bg-white p-4">
      <SelectField
        label="Same part in other vehicles (optional)"
        value={value ?? ''}
        onChange={(e) => {
          onChange(e.target.value === '' ? null : Number(e.target.value));
        }}
      >
        <option value="">Only the vehicles I list</option>
        {value !== null && library.isSuccess && chosen === undefined && (
          <option value={value}>No longer in the library</option>
        )}
        {parts.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
            {p.part_number ? ` (${p.part_number})` : ''}
          </option>
        ))}
      </SelectField>
      <FormError error={library.error} />
      {suggested.length > 0 && (
        <div className="text-sm" aria-live="polite">
          <p className="text-stone-700">The library has parts for a vehicle you picked:</p>
          <ul className="mt-1 flex flex-wrap gap-2">
            {suggested.map((p) => (
              <li key={p.id}>
                <button
                  type="button"
                  className="rounded border border-amber-600 px-2 py-0.5 text-amber-800 hover:bg-amber-50"
                  onClick={() => {
                    onChange(p.id);
                  }}
                >
                  Use {p.name}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {chosen ? (
        <FitmentList fitments={chosen.fitments} label="Also matches" />
      ) : (
        <p className="text-sm text-stone-600">
          Choose a part from the{' '}
          <Link to="/library" className="text-amber-700 underline">
            part library
          </Link>{' '}
          to match every vehicle that carries it.
        </p>
      )}
    </div>
  );
}
