import { Link } from 'react-router';

export function NotFound() {
  return (
    <section>
      <h1 className="text-2xl font-semibold">Nothing in this row</h1>
      <p className="mt-2 text-stone-600">
        That page doesn&apos;t exist.{' '}
        <Link to="/" className="text-amber-700 underline">
          Back to the dashboard
        </Link>
      </p>
    </section>
  );
}
