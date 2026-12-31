import type { Confidence, SourceKind } from '@/api/library';

/** How sure a fitment is, in words. It follows from the source and other users' votes. */
export const CONFIDENCE: Record<Confidence, { label: string; className: string }> = {
  high: { label: 'Factory parts book', className: 'bg-green-100 text-green-900' },
  medium: { label: 'Swapped or compared', className: 'bg-sky-100 text-sky-900' },
  low: { label: 'Reported, not confirmed', className: 'bg-orange-100 text-orange-900' },
  confirmed: { label: 'Confirmed by other users', className: 'bg-green-100 text-green-900' },
  disputed: { label: 'Disputed by other users', className: 'bg-red-100 text-red-900' },
  sample: { label: 'Sample data, not real', className: 'bg-purple-100 text-purple-900' },
};

export const SOURCE_KINDS: [SourceKind, string][] = [
  ['factory_book', "The maker's parts book lists the same part number"],
  ['first_hand', 'Someone swapped it, or compared the two'],
  ['secondhand', 'An article, a forum post or word of mouth'],
];
