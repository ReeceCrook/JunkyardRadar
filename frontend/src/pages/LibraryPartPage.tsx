import { Link, useNavigate, useParams } from 'react-router';

import { useLibrary, useSaveLibraryPart } from '@/api/library';
import { FormError } from '@/components/form';
import { PageHeading } from '@/components/PageHeading';
import { Spinner } from '@/components/Spinner';
import { LibraryPartForm } from '@/features/library/LibraryPartForm';

import { NotFound } from './NotFound';

/** /library/new and /library/:id (edit) share one form. */
export function LibraryPartPage() {
  const { id } = useParams();
  const partId = id === undefined ? null : Number(id);
  const library = useLibrary();
  const save = useSaveLibraryPart(partId);
  const navigate = useNavigate();

  if (partId !== null && library.isPending) return <Spinner label="Loading part…" />;
  if (partId !== null && library.isError) return <FormError error={library.error} />;
  const part = library.data?.find((p) => p.id === partId && !p.is_shared);
  if (partId !== null && part === undefined) return <NotFound />;

  return (
    <section className="max-w-2xl">
      <div className="mb-6">
        <Link to="/library" className="text-sm text-amber-700 underline">
          ← Part library
        </Link>
        <PageHeading className="mt-1">
          {part ? `Edit: ${part.name}` : 'Add a part to the library'}
        </PageHeading>
      </div>
      <LibraryPartForm
        key={partId}
        initial={part}
        busy={save.isPending}
        serverError={save.error}
        onSubmit={(body) => {
          save.mutate(body, { onSuccess: () => void navigate('/library') });
        }}
      />
    </section>
  );
}
