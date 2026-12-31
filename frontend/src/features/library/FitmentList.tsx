import type { Fitment } from '@/api/library';

import { FitDetails } from './FitDetails';
import { FitmentVotes } from './FitmentVotes';

interface Props {
  fitments: Fitment[];
  label: string;
  /** The shared part these belong to, if its votes should be shown. */
  votes?: { partId: number; canVote: boolean };
}

export function FitmentList({ fitments, label, votes }: Props) {
  return (
    <ul className="space-y-3 text-sm" aria-label={label}>
      {fitments.map((f) => (
        <li key={f.id}>
          <p className="font-medium">{f.summary}</p>
          <FitDetails fit={f} />
          {votes && <FitmentVotes fitment={f} {...votes} />}
        </li>
      ))}
    </ul>
  );
}
