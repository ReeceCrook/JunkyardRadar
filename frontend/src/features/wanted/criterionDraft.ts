import type { Platform } from '@/api/catalog';
import type { Criterion, CriterionIn } from '@/api/wanted';

/**
 * Form state for one donor-vehicle criterion. Years stay strings while editing so a
 * half-typed "19" isn't coerced to a number; `toCriterionIn` converts on submit.
 */
export interface CriterionDraft {
  key: string;
  mode: 'platform' | 'make';
  platformId: number | null;
  makeId: number | null;
  modelId: number | null;
  yearStart: string;
  yearEnd: string;
  bodyStyleId: number | null;
}

let nextKey = 0;
const newKey = () => `criterion-${String(++nextKey)}`;

export function emptyDraft(): CriterionDraft {
  return {
    key: newKey(),
    mode: 'platform',
    platformId: null,
    makeId: null,
    modelId: null,
    yearStart: '',
    yearEnd: '',
    bodyStyleId: null,
  };
}

export function draftFromCriterion(c: Criterion): CriterionDraft {
  return {
    key: newKey(),
    mode: c.platform ? 'platform' : 'make',
    platformId: c.platform?.id ?? null,
    makeId: c.make?.id ?? null,
    modelId: c.model?.id ?? null,
    yearStart: String(c.year_start),
    yearEnd: String(c.year_end),
    bodyStyleId: c.body_style?.id ?? null,
  };
}

/** Nothing chosen or typed yet. */
export function isBlank(d: CriterionDraft): boolean {
  return (
    d.platformId === null &&
    d.makeId === null &&
    d.yearStart === '' &&
    d.yearEnd === '' &&
    d.bodyStyleId === null
  );
}

const YEAR = /^\d{4}$/;

/** Returns the API payload, or a message describing what's missing. */
export function toCriterionIn(d: CriterionDraft, n: number): CriterionIn | string {
  const where = `Vehicle ${String(n)}`;
  if (d.mode === 'platform' && d.platformId === null) return `${where}: choose a platform`;
  if (d.mode === 'make' && d.makeId === null) return `${where}: choose a make`;
  if (!YEAR.test(d.yearStart) || !YEAR.test(d.yearEnd)) {
    return `${where}: enter four-digit years`;
  }
  const yearStart = Number(d.yearStart);
  const yearEnd = Number(d.yearEnd);
  if (yearStart > yearEnd) return `${where}: the first year must not be after the last`;
  return d.mode === 'platform'
    ? {
        platform_id: d.platformId,
        year_start: yearStart,
        year_end: yearEnd,
        body_style_id: d.bodyStyleId,
      }
    : {
        make_id: d.makeId,
        model_id: d.modelId,
        year_start: yearStart,
        year_end: yearEnd,
        body_style_id: d.bodyStyleId,
      };
}

/** Clamp a catalog span to something sensible to prefill ("present" → this year). */
export function spanToYears(start: number | null, end: number | null): [string, string] {
  if (start === null) return ['', ''];
  const thisYear = new Date().getFullYear();
  return [String(start), String(Math.min(end ?? thisYear, thisYear))];
}

/** Platform members built within [start, end], clipped, for the live preview. */
export function membersInRange(platform: Platform, start: number, end: number) {
  const byModel = new Map<string, { label: string; from: number; to: number }>();
  for (const m of platform.members) {
    const from = Math.max(m.year_start, start);
    const to = Math.min(m.year_end ?? end, end);
    if (from > to) continue;
    const label = `${m.make} ${m.model}`;
    const prev = byModel.get(label);
    byModel.set(label, {
      label,
      from: prev ? Math.min(prev.from, from) : from,
      to: prev ? Math.max(prev.to, to) : to,
    });
  }
  return [...byModel.values()].sort((a, b) => a.label.localeCompare(b.label));
}
