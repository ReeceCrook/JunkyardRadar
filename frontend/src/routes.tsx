import type { RouteObject } from 'react-router';

import { RedirectIfAuthenticated, RequireAuth } from './auth/guards';
import { Layout } from './components/Layout';
import { LoginPage } from './pages/LoginPage';
import { NotFound } from './pages/NotFound';
import { OnboardingPage } from './pages/OnboardingPage';
import { Placeholder } from './pages/Placeholder';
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
          { index: true, element: <Placeholder title="Dashboard" milestone="M6" /> },
          { path: 'onboarding', element: <OnboardingPage /> },
          { path: 'wanted', element: <WantedListPage /> },
          { path: 'wanted/new', element: <WantedPartPage /> },
          { path: 'wanted/:id', element: <WantedPartPage /> },
          { path: 'map', element: <Placeholder title="Map" milestone="M6" /> },
          { path: 'matches', element: <Placeholder title="Matches" milestone="M5" /> },
          { path: 'settings', element: <SettingsPage /> },
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
];
