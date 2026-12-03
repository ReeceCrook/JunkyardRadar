import { Navigate, Outlet, useLocation } from 'react-router';

import { useMe } from '@/api/me';
import { Spinner } from '@/components/Spinner';

import { useAuth } from './AuthContext';

/** Pages that work before the user has set a home location. */
const LOCATION_OPTIONAL = new Set(['/onboarding', '/settings']);

/** Gate for signed-in pages: redirects to /login, then to /onboarding until a location is set. */
export function RequireAuth() {
  const { status } = useAuth();
  const location = useLocation();
  const me = useMe(status === 'authenticated');

  if (status === 'loading') return <Spinner label="Restoring session…" />;
  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (me.isPending) return <Spinner label="Loading your garage…" />;
  if (me.isError) return <p className="p-6 text-red-700">Couldn&apos;t load your account.</p>;

  if (!me.data.has_location && !LOCATION_OPTIONAL.has(location.pathname)) {
    return <Navigate to="/onboarding" replace />;
  }
  return <Outlet />;
}

/** Login/register pages bounce signed-in users to the app. */
export function RedirectIfAuthenticated() {
  const { status } = useAuth();
  if (status === 'loading') return <Spinner label="Restoring session…" />;
  if (status === 'authenticated') return <Navigate to="/" replace />;
  return <Outlet />;
}
