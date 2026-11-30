import type { RouteObject } from 'react-router';

import { Layout } from './components/Layout';
import { NotFound } from './pages/NotFound';
import { Placeholder } from './pages/Placeholder';

// Exported as data (not JSX <Routes>) so tests can mount the exact same tree
// with a memory router.
export const routes: RouteObject[] = [
  {
    path: '/',
    element: <Layout />,
    children: [
      { index: true, element: <Placeholder title="Dashboard" milestone="M6" /> },
      { path: 'wanted', element: <Placeholder title="Wanted list" milestone="M4" /> },
      { path: 'map', element: <Placeholder title="Map" milestone="M6" /> },
      { path: 'matches', element: <Placeholder title="Matches" milestone="M5" /> },
      { path: 'settings', element: <Placeholder title="Settings" milestone="M2" /> },
      { path: '*', element: <NotFound /> },
    ],
  },
];
