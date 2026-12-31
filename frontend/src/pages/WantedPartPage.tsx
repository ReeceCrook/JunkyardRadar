import { Link, useNavigate, useParams, useSearchParams } from 'react-router';

import { ApiError } from '@/api/errors';
import { useLibrary } from '@/api/library';
import { useCreateWantedPart, useUpdateWantedPart, useWantedPart } from '@/api/wanted';
import { FormError } from '@/components/form';
import { PageHeading } from '@/components/PageHeading';
import { Spinner } from '@/components/Spinner';
import { WantedPartForm } from '@/features/wanted/WantedPartForm';

import { NotFound } from './NotFound';

/** /wanted/new and /wanted/:id (edit) share one form. */
export function WantedPartPage() {
  const { id } = useParams();
  return id === undefined ? <NewWantedPart /> : <EditWantedPart id={Number(id)} />;
}

function Header({ title }: { title: string }) {
  return (
    <div className="mb-6">
      <Link to="/wanted" className="text-sm text-amber-700 underline">
        ← Wanted list
      </Link>
      <PageHeading className="mt-1">{title}</PageHeading>
    </div>
  );
}

function NewWantedPart() {
  const create = useCreateWantedPart();
  const navigate = useNavigate();
  // ?library=12: "Watch for this part" on a looked-up number.
  const [params] = useSearchParams();
  const libraryId = Number(params.get('library'));
  const library = useLibrary();
  if (libraryId && library.isPending) return <Spinner label="Loading part…" />;
  return (
    <section className="max-w-2xl">
      <Header title="Add a wanted part" />
      <WantedPartForm
        from={library.data?.find((p) => libraryId !== 0 && p.id === libraryId)}
        submitLabel="Save part"
        busy={create.isPending}
        serverError={create.error}
        onSubmit={(body) => {
          create.mutate(body, { onSuccess: () => void navigate('/wanted') });
        }}
      />
    </section>
  );
}

function EditWantedPart({ id }: { id: number }) {
  const valid = Number.isInteger(id) && id > 0;
  const part = useWantedPart(valid ? id : null);
  const update = useUpdateWantedPart(id);
  const navigate = useNavigate();

  if (!valid || (part.error instanceof ApiError && part.error.status === 404)) return <NotFound />;
  if (part.isPending) return <Spinner label="Loading part…" />;
  if (part.isError) return <FormError error={part.error} />;

  return (
    <section className="max-w-2xl">
      <Header title={`Edit: ${part.data.name}`} />
      <WantedPartForm
        // Remount if the server copy changes identity (e.g. navigating between parts).
        key={part.data.id}
        initial={part.data}
        submitLabel="Save changes"
        busy={update.isPending}
        serverError={update.error}
        onSubmit={(body) => {
          update.mutate(body, { onSuccess: () => void navigate('/wanted') });
        }}
      />
    </section>
  );
}
