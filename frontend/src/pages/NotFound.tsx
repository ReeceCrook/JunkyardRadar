import { Link } from 'react-router';
import { PageHeading } from '@/components/PageHeading';

export function NotFound() {
  return (
    <section>
      <PageHeading>Nothing in this row</PageHeading>
      <p className="mt-2 text-stone-600">
        That page doesn&apos;t exist.{' '}
        <Link to="/" className="text-amber-700 underline">
          Back to the dashboard
        </Link>
      </p>
    </section>
  );
}
