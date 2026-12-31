import { NavLink, Outlet } from 'react-router';

import { useMatchSummary } from '@/api/matches';
import { useMe } from '@/api/me';

import { HealthBadge } from './HealthBadge';
import { UserMenu } from './UserMenu';

const NAV = [
  { to: '/', label: 'Dashboard', end: true },
  { to: '/wanted', label: 'Wanted list' },
  { to: '/lookup', label: 'Look up a number' },
  { to: '/library', label: 'Part library' },
  { to: '/map', label: 'Map' },
  { to: '/matches', label: 'Matches' },
  { to: '/settings', label: 'Settings' },
] as const;

export function Layout() {
  // Until a home location is set, every page redirects to onboarding, so nav links would
  // only bounce the user back. Hide them rather than offer dead ends.
  const { data: user } = useMe();
  const showNav = user?.has_location === true;
  const unseen = useMatchSummary({ enabled: showNav }).data?.unseen ?? 0;

  return (
    <div className="min-h-screen">
      <header className="bg-stone-900 text-stone-100">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <span className="font-bold tracking-tight">Junkyard Radar</span>
          {showNav && (
            <nav className="flex flex-wrap gap-4 text-sm" aria-label="Main">
              {NAV.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={'end' in item}
                  className={({ isActive }) =>
                    isActive ? 'text-amber-400' : 'text-stone-300 hover:text-white'
                  }
                >
                  {item.label}{' '}
                  {item.to === '/matches' && unseen > 0 && (
                    <span className="ml-0.5 rounded-full bg-amber-500 px-1.5 py-0.5 text-xs font-semibold text-stone-900">
                      {unseen} new
                    </span>
                  )}
                </NavLink>
              ))}
            </nav>
          )}
          <div className="ml-auto flex max-w-full min-w-0 items-center gap-4">
            <HealthBadge />
            <UserMenu />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}
