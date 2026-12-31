import type { Fitment } from '@/api/library';

import { FitDetails } from './FitDetails';

export function FitmentList({ fitments, label }: { fitments: Fitment[]; label: string }) {
  return (
    <ul className="space-y-3 text-sm" aria-label={label}>
      {fitments.map((f) => (
        <li key={f.id}>
          <p className="font-medium">{f.summary}</p>
          <FitDetails fit={f} />
        </li>
      ))}
    </ul>
  );
}
