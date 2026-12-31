import { useHealth } from '@/api/health';

export function HealthBadge() {
  const { isPending, isError } = useHealth();

  const [label, color] = isPending
    ? ['Checking API…', 'bg-stone-300']
    : isError
      ? ['API offline', 'bg-red-500']
      : ['API online', 'bg-emerald-500'];

  return (
    <span className="inline-flex shrink-0 items-center gap-2 text-xs text-stone-300" role="status">
      <span className={`h-2 w-2 rounded-full ${color}`} aria-hidden="true" />
      {label}
    </span>
  );
}
