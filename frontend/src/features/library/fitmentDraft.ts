import type { Fitment, FitmentIn, LibraryPart, SourceKind } from '@/api/library';
import type { CriterionDraft } from '@/features/wanted/criterionDraft';

/** Form state for one fitment. Years stay strings while they're being typed. */
export interface FitmentDraft {
  key: string;
  makeId: number | null;
  modelId: number | null;
  yearStart: string;
  yearEnd: string;
  bodyStyleId: number | null;
  sourceKind: SourceKind | '';
  source: string;
  sourceUrl: string;
  checkNote: string;
}

let nextKey = 0;
const newKey = () => `fitment-${String(++nextKey)}`;

/** The next vehicle usually comes from the same source, so carry that over. */
export function emptyFitment(previous?: FitmentDraft): FitmentDraft {
  return {
    key: newKey(),
    makeId: null,
    modelId: null,
    yearStart: '',
    yearEnd: '',
    bodyStyleId: null,
    sourceKind: previous?.sourceKind ?? '',
    source: previous?.source ?? '',
    sourceUrl: previous?.sourceUrl ?? '',
    checkNote: '',
  };
}

export function draftFromFitment(f: Fitment): FitmentDraft {
  return {
    key: newKey(),
    makeId: f.make?.id ?? null,
    modelId: f.model?.id ?? null,
    yearStart: String(f.year_start),
    yearEnd: String(f.year_end),
    bodyStyleId: f.body_style?.id ?? null,
    sourceKind: f.source_kind,
    source: f.source,
    sourceUrl: f.source_url ?? '',
    checkNote: f.check_note ?? '',
  };
}

const YEAR = /^\d{4}$/;

/** Returns the API payload, or a message describing what's missing. */
export function toFitmentIn(d: FitmentDraft, n: number): FitmentIn | string {
  const where = `Vehicle ${String(n)}`;
  if (d.makeId === null || d.modelId === null) return `${where}: choose a make and a model`;
  if (!YEAR.test(d.yearStart) || !YEAR.test(d.yearEnd)) return `${where}: enter four-digit years`;
  if (Number(d.yearStart) > Number(d.yearEnd)) {
    return `${where}: the first year must not be after the last`;
  }
  if (d.sourceKind === '') return `${where}: choose how you know it fits`;
  if (d.source.trim().length < 3) return `${where}: say where that comes from`;
  return {
    make_id: d.makeId,
    model_id: d.modelId,
    year_start: Number(d.yearStart),
    year_end: Number(d.yearEnd),
    body_style_id: d.bodyStyleId,
    source_kind: d.sourceKind,
    source: d.source.trim(),
    source_url: d.sourceUrl.trim() || null,
    check_note: d.checkNote.trim() || null,
  };
}

/** Library parts that contain every word of the search, in their name, number or vehicles. */
export function searchLibrary(library: LibraryPart[], search: string): LibraryPart[] {
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  return library.filter((p) => {
    const vehicles = p.fitments.map((f) => f.summary);
    const text = [p.name, p.part_number, p.casting_numbers, ...vehicles].join(' ').toLowerCase();
    return words.every((w) => text.includes(w));
  });
}

/** The parts that share the most words with a name first, keeping the order otherwise. */
export function closestFirst(parts: LibraryPart[], name: string): LibraryPart[] {
  const words = name.toLowerCase().match(/[a-z0-9]{3,}/g) ?? [];
  const score = (p: LibraryPart) => words.filter((w) => p.name.toLowerCase().includes(w)).length;
  return parts.toSorted((a, b) => score(b) - score(a));
}

/** Library parts with a fitment for a vehicle the user has picked in the wanted-part form. */
export function partsFitting(library: LibraryPart[], drafts: CriterionDraft[]): LibraryPart[] {
  return library.filter((part) =>
    part.fitments.some((f) =>
      drafts.some(
        (d) =>
          d.mode === 'make' &&
          d.modelId !== null &&
          d.modelId === f.model?.id &&
          YEAR.test(d.yearStart) &&
          YEAR.test(d.yearEnd) &&
          Number(d.yearStart) <= f.year_end &&
          Number(d.yearEnd) >= f.year_start,
      ),
    ),
  );
}

/** With more than this, show the count and let the user open the list. */
export const MANY_FITMENTS = 6;

/** "Fits 9 models, 1972–1974" */
export function vehicleCount({ fitments }: LibraryPart): string {
  const models = new Set(fitments.map((f) => f.model?.id)).size;
  const from = Math.min(...fitments.map((f) => f.year_start));
  const to = Math.max(...fitments.map((f) => f.year_end));
  const years = from === to ? String(from) : `${String(from)}–${String(to)}`;
  return `Fits ${String(models)} ${models === 1 ? 'model' : 'models'}, ${years}`;
}
