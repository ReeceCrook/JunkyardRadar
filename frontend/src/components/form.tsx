import { type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, useId } from 'react';

/*
 * Labels are associated with explicit id/htmlFor rather than by wrapping the control.
 * When a <label> wraps a <select>, real browsers can fold the selected option's text into
 * the accessible name ("Platform Choose a platform…"), which screen readers then read
 * aloud. Explicit association keeps the name exactly the label text.
 */

const controlClass =
  'mt-1 block w-full rounded-md border border-stone-300 bg-white px-3 py-2 shadow-sm focus:border-amber-500 focus:ring-2 focus:ring-amber-200 focus:outline-none disabled:bg-stone-100';
const labelClass = 'text-sm font-medium text-stone-700';

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  hint?: ReactNode;
}

/** Labelled input; a hint is linked with aria-describedby (announced as a description). */
export function Field({ label, hint, className, ...input }: FieldProps) {
  const id = useId();
  const hintId = `${id}-hint`;
  return (
    <div>
      <label htmlFor={id} className={labelClass}>
        {label}
      </label>
      <input
        id={id}
        aria-describedby={hint !== undefined ? hintId : undefined}
        className={`${controlClass} ${className ?? ''}`}
        {...input}
      />
      {hint !== undefined && (
        <p id={hintId} className="mt-1 text-xs text-stone-500">
          {hint}
        </p>
      )}
    </div>
  );
}

interface SelectFieldProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string;
  children: ReactNode;
}

export function SelectField({ label, className, children, ...select }: SelectFieldProps) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id} className={labelClass}>
        {label}
      </label>
      <select id={id} className={controlClass} {...select}>
        {children}
      </select>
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
