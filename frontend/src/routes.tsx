import type { RouteObject } from 'react-router';

import { RedirectIfAuthenticated, RequireAuth } from './auth/guards';
import { Layout } from './components/Layout';
import { DashboardPage } from './pages/DashboardPage';
import { LibraryPage } from './pages/LibraryPage';
import { LibraryPartPage } from './pages/LibraryPartPage';
import { LoginPage } from './pages/LoginPage';
import { LookupPage } from './pages/LookupPage';
import { MapPage } from './pages/MapPage';
import { MatchesPage } from './pages/MatchesPage';
import { NotFound } from './pages/NotFound';
import { OnboardingPage } from './pages/OnboardingPage';
import { RegisterPage } from './pages/RegisterPage';
import { SettingsPage } from './pages/SettingsPage';
import { WantedListPage } from './pages/WantedListPage';
import { WantedPartPage } from './pages/WantedPartPage';

// Exported as data (not JSX <Routes>) so tests can mount the exact same tree
// with a memory router.
export const routes: RouteObject[] = [
  {
    element: <RedirectIfAuthenticated />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
    ],
  },
  {
    element: <RequireAuth />,
    children: [
      {
        path: '/',
        element: <Layout />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: 'onboarding', element: <OnboardingPage /> },
          { path: 'wanted', element: <WantedListPage /> },
          { path: 'wanted/new', element: <WantedPartPage /> },
          { path: 'wanted/:id', element: <WantedPartPage /> },
          { path: 'lookup', element: <LookupPage /> },
          { path: 'library', element: <LibraryPage /> },
          { path: 'library/new', element: <LibraryPartPage /> },
          { path: 'library/:id', element: <LibraryPartPage /> },
          { path: 'map', element: <MapPage /> },
          { path: 'matches', element: <MatchesPage /> },
          { path: 'settings', element: <SettingsPage /> },
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
];
