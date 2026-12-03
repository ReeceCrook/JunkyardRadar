export function Spinner({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-3 p-6 text-stone-600" role="status">
      <span
        className="h-4 w-4 animate-spin rounded-full border-2 border-stone-300 border-t-amber-600"
        aria-hidden="true"
      />
      {label}
    </div>
  );
}
