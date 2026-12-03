import { type SubmitEvent, useState } from 'react';

import { type User, useSetLocation } from '@/api/me';
import { Field, FormError, SubmitButton } from '@/components/form';

const RADIUS_CHOICES = [25, 50, 100, 150, 250, 500] as const;

interface Props {
  user: User;
  submitLabel: string;
  onSaved?: (user: User) => void;
}

/**
 * Home location by ZIP or by the browser's geolocation, plus search radius.
 * Coordinates are only used when the user clicks "Use my current location".
 */
export function LocationForm({ user, submitLabel, onSaved }: Props) {
  const [zip, setZip] = useState(user.home_zip ?? '');
  const [radius, setRadius] = useState(Math.round(user.search_radius_miles));
  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [geoError, setGeoError] = useState<Error | null>(null);
  const mutation = useSetLocation();

  function locateMe() {
    setGeoError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({ lat: pos.coords.latitude, lng: pos.coords.longitude });
        setZip('');
      },
      () => {
        setGeoError(new Error('Couldn’t get your location. Enter a ZIP code instead.'));
      },
      { timeout: 10_000 },
    );
  }

  function onSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = coords ? { ...coords, radius_miles: radius } : { zip, radius_miles: radius };
    mutation.mutate(body, { onSuccess: onSaved });
  }

  return (
    <form className="space-y-4" onSubmit={onSubmit}>
      {coords ? (
        <p className="rounded-md bg-stone-100 px-3 py-2 text-sm">
          Using your current location ({coords.lat.toFixed(3)}, {coords.lng.toFixed(3)}).{' '}
          <button
            type="button"
            className="text-amber-700 underline"
            onClick={() => {
              setCoords(null);
            }}
          >
            Use a ZIP instead
          </button>
        </p>
      ) : (
        <div className="flex items-end gap-3">
          <div className="w-32">
            <Field
              label="Home ZIP code"
              inputMode="numeric"
              autoComplete="postal-code"
              pattern="\d{5}"
              maxLength={5}
              required
              value={zip}
              onChange={(e) => {
                setZip(e.target.value.replace(/\D/g, ''));
              }}
            />
          </div>
          {'geolocation' in navigator && (
            <button
              type="button"
              className="pb-2 text-sm text-amber-700 underline"
              onClick={locateMe}
            >
              Use my current location
            </button>
          )}
        </div>
      )}

      <label className="block">
        <span className="text-sm font-medium text-stone-700">Search radius</span>
        <select
          className="mt-1 block rounded-md border border-stone-300 px-3 py-2"
          value={radius}
          onChange={(e) => {
            setRadius(Number(e.target.value));
          }}
        >
          {/* Keep a custom saved value selectable even if it isn't a preset. */}
          {[...new Set([...RADIUS_CHOICES, radius])]
            .sort((a, b) => a - b)
            .map((miles) => (
              <option key={miles} value={miles}>
                {miles} miles
              </option>
            ))}
        </select>
      </label>

      <FormError error={geoError ?? mutation.error} />
      <SubmitButton busy={mutation.isPending}>{submitLabel}</SubmitButton>
      {mutation.isSuccess && !onSaved && (
        <p className="text-sm text-emerald-700" role="status">
          Saved.
        </p>
      )}
    </form>
  );
}
