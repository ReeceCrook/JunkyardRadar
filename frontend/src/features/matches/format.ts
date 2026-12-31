import type { Match } from '@/api/matches';

type Vehicle = Match['vehicle'];

const dayFormat = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric' });
const plainDayFormat = new Intl.DateTimeFormat('en-US', {
  month: 'short',
  day: 'numeric',
  timeZone: 'UTC',
});

/** "Dec 3" for a timestamp, in the reader's time zone. */
export function formatDay(timestamp: string): string {
  return dayFormat.format(new Date(timestamp));
}

/**
 * The day the yard says the car was set out, or else the day we first saw it. The yard's is
 * a plain date, which JS parses as UTC midnight: formatting it locally would show the day
 * before anywhere west of Greenwich.
 */
export function arrivalDay(v: Vehicle): string {
  return v.arrived_on ? plainDayFormat.format(new Date(v.arrived_on)) : formatDay(v.first_seen_at);
}

export function vehicleName(v: Vehicle): string {
  return `${v.year} ${v.make ?? v.raw_make} ${v.model ?? v.raw_model}`;
}

/** "Row 12, stall 4", or null when the yard doesn't say. */
export function spotInYard(v: Vehicle): string | null {
  const spot = [v.row && `row ${v.row}`, v.stall && `stall ${v.stall}`].filter(Boolean).join(', ');
  return spot ? spot.charAt(0).toUpperCase() + spot.slice(1) : null;
}

export function formatMiles(miles: number | null): string | null {
  return miles === null ? null : `${Math.round(miles)} mi`;
}

export function countOf(n: number, singular: string, plural = `${singular}s`): string {
  return `${n.toLocaleString('en-US')} ${n === 1 ? singular : plural}`;
}
