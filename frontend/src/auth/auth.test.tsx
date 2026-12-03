import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { mockBackend, newUser, PASSWORD } from '@/test/mockBackend';
import { renderRoute } from '@/test/render';

describe('auth flows', () => {
  it('sends anonymous visitors to the login page, then back where they were going', async () => {
    mockBackend({ loggedIn: false });
    const { router } = renderRoute('/settings');

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Email'), 'restorer@example.com');
    await userEvent.type(screen.getByLabelText('Password'), PASSWORD);
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/settings');
    expect(screen.getByText('Chevelle Guy')).toBeInTheDocument(); // user menu
  });

  it('shows the server error on a failed login', async () => {
    mockBackend({ loggedIn: false });
    renderRoute('/login');

    await userEvent.type(await screen.findByLabelText('Email'), 'restorer@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'wrong password');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password');
  });

  it('restores a session from the refresh cookie on page load', async () => {
    const backend = mockBackend({ loggedIn: true });
    renderRoute('/');
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    expect(backend.refreshCalls).toBe(1);
  });

  it('bounces signed-in users away from the login page', async () => {
    mockBackend({ loggedIn: true });
    const { router } = renderRoute('/login');
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/');
  });

  it('registers, then requires a location before showing the app', async () => {
    const backend = mockBackend({ loggedIn: false, user: newUser });
    const { router } = renderRoute('/register');

    await userEvent.type(await screen.findByLabelText('Email'), 'new@example.com');
    await userEvent.type(screen.getByLabelText('Password'), PASSWORD);
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));

    expect(await screen.findByRole('heading', { name: /garage/ })).toBeInTheDocument();

    // No nav to escape through during onboarding, and deep links redirect back.
    expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument();
    await act(() => router.navigate('/map'));
    expect(router.state.location.pathname).toBe('/onboarding');

    // Unknown ZIP shows the server's message.
    await userEvent.type(screen.getByLabelText('Home ZIP code'), '00000');
    await userEvent.click(screen.getByRole('button', { name: 'Start watching yards' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Unknown ZIP code: 00000');

    await userEvent.clear(screen.getByLabelText('Home ZIP code'));
    await userEvent.type(screen.getByLabelText('Home ZIP code'), '80921');
    await userEvent.selectOptions(screen.getByLabelText('Search radius'), '150');
    await userEvent.click(screen.getByRole('button', { name: 'Start watching yards' }));

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument();
    expect(backend.user).toMatchObject({ home_zip: '80921', search_radius_miles: 150 });
  });

  it('signs out and returns to the login page', async () => {
    const backend = mockBackend({ loggedIn: true });
    renderRoute('/');

    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }));
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    await waitFor(() => {
      expect(backend.loggedIn).toBe(false);
    });
  });
});

describe('settings', () => {
  it('updates profile and alert preferences', async () => {
    const backend = mockBackend({ loggedIn: true });
    renderRoute('/settings');

    const name = await screen.findByLabelText('Display name');
    await userEvent.clear(name);
    await userEvent.type(name, 'Mopar Mike');
    await userEvent.click(screen.getByLabelText(/Email me/));
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }));

    await waitFor(() => {
      expect(backend.user).toMatchObject({
        display_name: 'Mopar Mike',
        email_alerts_enabled: false,
      });
    });
    expect(await screen.findByText('Mopar Mike')).toBeInTheDocument(); // header updates too
  });
});
