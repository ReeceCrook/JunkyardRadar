import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';

import { mockBackend } from './test/mockBackend';
import { mockMatches } from './test/mockMatches';
import { mockWanted } from './test/mockWanted';
import { renderRoute } from './test/render';
import { server } from './test/server';

describe('app shell (signed in)', () => {
  beforeEach(() => {
    mockBackend({ loggedIn: true });
    mockWanted();
    mockMatches();
  });

  it('renders the dashboard and reports the API as online', async () => {
    renderRoute('/');
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    expect(await screen.findByText('API online')).toBeInTheDocument();
  });

  it('shows the API as offline when the health check fails', async () => {
    server.use(http.get('*/api/v1/health', () => new HttpResponse(null, { status: 500 })));
    renderRoute('/');
    expect(await screen.findByText('API offline')).toBeInTheDocument();
  });

  it('navigates between sections', async () => {
    renderRoute('/');
    await userEvent.click(await screen.findByRole('link', { name: 'Wanted list' }));
    expect(screen.getByRole('heading', { name: 'Wanted list' })).toBeInTheDocument();
    expect(document.title).toBe('Wanted list · Junkyard Radar');
  });

  it('renders a not-found page for unknown routes', async () => {
    renderRoute('/nope');
    expect(await screen.findByRole('heading', { name: 'Nothing in this row' })).toBeInTheDocument();
  });
});
