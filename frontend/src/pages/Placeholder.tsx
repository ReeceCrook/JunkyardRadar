interface Props {
  title: string;
  milestone: string;
}

/** Stand-in for pages built in later milestones. */
export function Placeholder({ title, milestone }: Props) {
  return (
    <section>
      <h1 className="text-2xl font-semibold">{title}</h1>
      <p className="mt-2 text-stone-600">Coming in {milestone}.</p>
    </section>
  );
}
