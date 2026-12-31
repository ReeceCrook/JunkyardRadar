import { useNavigate } from 'react-router';

import { useMe } from '@/api/me';
import { LocationForm } from '@/features/settings/LocationForm';
import { PageHeading } from '@/components/PageHeading';

export function OnboardingPage() {
  const { data: user } = useMe();
  const navigate = useNavigate();
  if (!user) return null; // RequireAuth already waits for this

  return (
    <section className="max-w-lg">
      <PageHeading>Where’s your garage?</PageHeading>
      <p className="mt-2 mb-6 text-stone-600">
        We&apos;ll watch yards within your search radius and tell you when a donor car for something
        on your wanted list shows up.
      </p>
      <LocationForm
        user={user}
        submitLabel="Start watching yards"
        onSaved={() => {
          void navigate('/', { replace: true });
        }}
      />
    </section>
  );
}
