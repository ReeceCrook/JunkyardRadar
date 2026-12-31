import type { Fitment } from '@/api/library';

import { FitDetails } from './FitDetails';
import { FitmentVotes } from './FitmentVotes';

interface Props {
  fitments: Fitment[];
  label: string;
  /** The shared part these belong to, if its votes should be shown. */
  votes?: { partId: number; canVote: boolean };
}

/** Fitments with the same source, confidence and advice, together. */
function byReason(fitments: Fitment[]): Fitment[][] {
  const groups = new Map<string, Fitment[]>();
  for (const f of fitments) {
    const key = JSON.stringify([f.confidence, f.source, f.source_url, f.check_note]);
    groups.set(key, [...(groups.get(key) ?? []), f]);
  }
  return [...groups.values()];
}

export function FitmentList({ fitments, label, votes }: Props) {
  if (votes === undefined) {
    // One book page often covers a dozen models: say why once.

    return (
      <ul className="space-y-3 text-sm" aria-label={label}>
        {byReason(fitments).map((group) => (
          <li key={group[0]?.id}>
            <p className="font-medium">{group.map((f) => f.summary).join('; ')}</p>
            {group[0] && <FitDetails fit={group[0]} />}
          </li>
        ))}
      </ul>
    );
  }
  return (
    <ul className="space-y-3 text-sm" aria-label={label}>
      {fitments.map((f) => (
        <li key={f.id}>
          <p className="font-medium">{f.summary}</p>
          <FitDetails fit={f} />
          <FitmentVotes fitment={f} {...votes} />
        </li>
      ))}
    </ul>
  );
}
