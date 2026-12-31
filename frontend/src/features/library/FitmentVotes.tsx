import { type Fitment, useVoteOnFitment } from '@/api/library';
import { FormError } from '@/components/form';

interface Props {
  fitment: Fitment;
  partId: number;
  canVote: boolean;
}

/** What other users say about a shared fitment, and a way to add to it. */
export function FitmentVotes({ fitment, partId, canVote }: Props) {
  const vote = useVoteOnFitment();
  const button = (fits: boolean, text: string) => {
    const pressed = fitment.my_vote === fits;
    return (
      <button
        type="button"
        aria-pressed={pressed}
        aria-label={`${text}: ${fitment.summary}`}
        disabled={vote.isPending}
        className={`rounded border px-2 py-0.5 disabled:opacity-50 ${
          pressed
            ? 'border-stone-800 bg-stone-800 text-white'
            : 'border-stone-300 hover:bg-stone-100'
        }`}
        onClick={() => {
          vote.mutate({ partId, fitmentId: fitment.id, fits: pressed ? null : fits });
        }}
      >
        {text}
      </button>
    );
  };
  return (
    <>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {canVote && button(true, 'It fits')}
        {canVote && button(false, 'It doesn’t fit')}
        <span className="text-stone-600">
          Other users: {fitment.confirm_count} say it fits, {fitment.dispute_count} say it doesn’t
        </span>
      </div>
      <FormError error={vote.error} />
    </>
  );
}
