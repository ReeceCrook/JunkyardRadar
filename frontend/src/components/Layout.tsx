import { NavLink, Outlet } from 'react-router';

import { HealthBadge } from './HealthBadge';
import { UserMenu } from './UserMenu';

const NAV = [
  { to: '/', label: 'Dashboard', end: true },
  { to: '/wanted', label: 'Wanted list' },
  { to: '/map', label: 'Map' },
  { to: '/matches', label: 'Matches' },
  { to: '/settings', label: 'Settings' },
] as const;

export function Layout() {
  return (
    <div className="min-h-screen">
      <header className="bg-stone-900 text-stone-100">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <span className="font-bold tracking-tight">Junkyard Radar</span>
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
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-4">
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
