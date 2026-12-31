import type { Confidence } from '@/api/library';

import { CONFIDENCE } from './confidence';

export function ConfidenceBadge({ confidence }: { confidence: Confidence }) {
  const { label, className } = CONFIDENCE[confidence];
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium whitespace-nowrap ${className}`}>
      {label}
    </span>
  );
}

interface Props {
  fit: {
    confidence: Confidence;
    source: string;
    source_url: string | null;
    check_note: string | null;
  };
}

/** Who says it fits, how sure that is, and what to look at before paying. */
export function FitDetails({ fit }: Props) {
  return (
    <>
      <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-stone-600">
        <ConfidenceBadge confidence={fit.confidence} />
        <span className="min-w-0 break-words">
          Source:{' '}
          {fit.source_url === null ? (
            fit.source
          ) : (
            <a
              href={fit.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-amber-700 underline"
            >
              {fit.source}
            </a>
          )}
        </span>
      </p>
      <p className="mt-1 text-stone-700">
        {fit.check_note === null ? (
          'Options can differ, so compare it with yours before you pay.'
        ) : (
          <>
            <span className="font-medium">Check on the car:</span> {fit.check_note}
          </>
        )}
      </p>
    </>
  );
}
