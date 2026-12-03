import { type InputHTMLAttributes, type ReactNode, useId } from 'react';

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  hint?: ReactNode;
}

/**
 * Labelled input. The hint sits *outside* the <label> and is linked with
 * aria-describedby, so the accessible name stays just the label ("Password") and
 * screen readers announce the hint as a description.
 */
export function Field({ label, hint, className, ...input }: FieldProps) {
  const hintId = useId();
  return (
    <div>
      <label className="block">
        <span className="text-sm font-medium text-stone-700">{label}</span>
        <input
          aria-describedby={hint !== undefined ? hintId : undefined}
          className={`mt-1 block w-full rounded-md border border-stone-300 px-3 py-2 shadow-sm focus:border-amber-500 focus:ring-2 focus:ring-amber-200 focus:outline-none ${className ?? ''}`}
          {...input}
        />
      </label>
      {hint !== undefined && (
        <p id={hintId} className="mt-1 text-xs text-stone-500">
          {hint}
        </p>
      )}
    </div>
  );
}

export function FormError({ error }: { error: Error | null }) {
  if (error === null) return null;
  return (
    <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">
      {error.message}
    </p>
  );
}

export function SubmitButton({ busy, children }: { busy: boolean; children: ReactNode }) {
  return (
    <button
      type="submit"
      disabled={busy}
      className="rounded-md bg-amber-600 px-4 py-2 font-medium text-white hover:bg-amber-700 disabled:opacity-60"
    >
      {busy ? 'Working…' : children}
    </button>
  );
}
