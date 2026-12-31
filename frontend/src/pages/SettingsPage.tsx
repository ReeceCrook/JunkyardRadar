import { type SubmitEvent, useState } from 'react';

import { type User, useMe, useUpdateMe } from '@/api/me';
import { Field, FormError, SubmitButton } from '@/components/form';
import { LocationForm } from '@/features/settings/LocationForm';
import { PageHeading } from '@/components/PageHeading';

export function SettingsPage() {
  const { data: user } = useMe();
  if (!user) return null;

  return (
    <div className="max-w-lg space-y-10">
      <PageHeading>Settings</PageHeading>
      <section>
        <h2 className="mb-4 text-lg font-semibold">Location &amp; radius</h2>
        <LocationForm user={user} submitLabel="Save location" />
      </section>
      <section>
        <h2 className="mb-4 text-lg font-semibold">Profile &amp; alerts</h2>
        <ProfileForm user={user} />
      </section>
    </div>
  );
}

function ProfileForm({ user }: { user: User }) {
  const [displayName, setDisplayName] = useState(user.display_name ?? '');
  const [emailAlerts, setEmailAlerts] = useState(user.email_alerts_enabled);
  const mutation = useUpdateMe();

  function onSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    mutation.mutate({
      display_name: displayName.trim() || null,
      email_alerts_enabled: emailAlerts,
    });
  }

  return (
    <form className="space-y-4" onSubmit={onSubmit}>
      <Field label="Email" value={user.email} disabled readOnly />
      <Field
        label="Display name"
        maxLength={80}
        value={displayName}
        onChange={(e) => {
          setDisplayName(e.target.value);
        }}
      />
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={emailAlerts}
          onChange={(e) => {
            setEmailAlerts(e.target.checked);
          }}
        />
        <span className="text-sm">Email me when a matching donor car arrives</span>
      </label>
      <FormError error={mutation.error} />
      <SubmitButton busy={mutation.isPending}>Save profile</SubmitButton>
      {mutation.isSuccess && (
        <p className="text-sm text-emerald-700" role="status">
          Saved.
        </p>
      )}
    </form>
  );
}
