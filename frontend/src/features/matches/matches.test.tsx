import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';

import { mockBackend } from '@/test/mockBackend';
import { match, mockMatches, yard } from '@/test/mockMatches';
import { mockWanted, savedPart } from '@/test/mockWanted';
import { renderRoute } from '@/test/render';
import { server } from '@/test/server';

import { arrivalDay } from './format';

beforeEach(() => {
  mockBackend({ loggedIn: true });
  mockWanted([savedPart()]);
  mockMatches();
});

async function cars() {
  const list = await screen.findByRole('list', { name: 'Matching cars' });
  return within(list)
    .queryAllByRole('heading', { level: 3 })
    .map((h) => h.textContent);
}

describe('matches page', () => {
  it('describes the car, where it is, and which part it is for', async () => {
    mockMatches({
      matches: [
        match(1, {
          parts: [{ id: 1, name: 'Bumper', unconfirmed: true, listed: true, fit: null }],
        }),
      ],
      yards: [yard(1)],
    });
    renderRoute('/matches');
    expect(await screen.findByRole('heading', { name: '1970 Chevrolet Chevelle' })).toBeVisible();
    expect(screen.getByText('Arrived Dec 1')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Yard 1' })).toBeInTheDocument();
    expect(screen.getByText(/Pueblo, CO · 10 mi/)).toBeInTheDocument();
    expect(screen.getByText('red · Row 12, stall 4 · Stock number S1')).toBeInTheDocument();
    expect(screen.getByText('Bumper')).toHaveTextContent('(check body style or engine)');
    expect(screen.getByText('1 car')).toBeInTheDocument();
  });

  it('falls back to the yard’s own words for an unknown car', async () => {
    mockMatches({ matches: [match(1, { vehicle: { model: null, raw_model: 'ODDBALL' } })] });
    renderRoute('/matches');
    expect(
      await screen.findByRole('heading', { name: '1970 Chevrolet ODDBALL' }),
    ).toBeInTheDocument();
  });

  it('filters by part and yard, keeping the filters in the URL', async () => {
    mockWanted([savedPart(), savedPart({ id: 2, name: 'Mirror' })]);
    const [a, b] = [yard(1), yard(2)];
    const mirror = [{ id: 2, name: 'Mirror', unconfirmed: false, listed: true, fit: null }];
    mockMatches({
      yards: [a, b],
      matches: [
        match(1, { at: a, vehicle: { year: 1968 } }),
        match(2, { at: b, vehicle: { year: 1969 } }),
        match(3, { at: b, parts: mirror, vehicle: { year: 1971 } }),
      ],
    });
    const { router } = renderRoute('/matches');
    expect(await cars()).toHaveLength(3);

    await screen.findByRole('option', { name: 'Yard 2' });
    await userEvent.selectOptions(screen.getByLabelText('Yard'), 'Yard 2');
    await waitFor(async () => {
      expect(await cars()).toHaveLength(2);
    });
    await userEvent.selectOptions(screen.getByLabelText('Part'), 'Mirror');
    await waitFor(async () => {
      expect(await cars()).toEqual(['1971 Chevrolet Chevelle']);
    });
    expect(router.state.location.search).toBe('?yard=yard-2&part=2');
  });

  it('shows cars that have left only when asked', async () => {
    mockMatches({ matches: [match(1, { vehicle: { removed_at: '2026-12-05T18:00:00Z' } })] });
    renderRoute('/matches');
    expect(await screen.findByText(/No matches yet/)).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText('Include cars that have left'));
    expect(await screen.findByText('Left Dec 5')).toBeInTheDocument();
  });

  it('pages through long lists and returns to page one on a new filter', async () => {
    mockMatches({
      matches: Array.from({ length: 30 }, (_, i) => match(i + 1)),
      yards: [yard(1)],
    });
    const { router } = renderRoute('/matches');
    vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined);
    expect(await cars()).toHaveLength(25);
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByText('Page 2 of 2')).toBeInTheDocument();
    await waitFor(async () => {
      expect(await cars()).toHaveLength(5);
    });
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
    await screen.findByRole('option', { name: 'Yard 1' });
    await userEvent.selectOptions(screen.getByLabelText('Yard'), 'Yard 1');
    expect(router.state.location.search).toBe('?yard=yard-1');
  });

  it('ignores nonsense in the URL', async () => {
    mockMatches({ matches: [match(1)] });
    renderRoute('/matches?part=abc&page=-3');
    expect(await cars()).toHaveLength(1);
  });

  it('counts new cars in the menu until they’ve been on screen', async () => {
    mockMatches({ matches: [match(1, { isNew: true }), match(2)], yards: [yard(1)] });
    renderRoute('/');
    await userEvent.click(await screen.findByRole('link', { name: 'Matches 1 new' }));
    expect(await cars()).toHaveLength(2);
    expect(screen.getAllByText('New')).toHaveLength(1);
    expect(await screen.findByRole('link', { name: 'Matches' })).toBeInTheDocument();
  });

  it('flags a car that covers several parts, and can show only those', async () => {
    const wants = ['Hood', 'Fender'].map((name, i) => ({
      id: i + 1,
      name,
      unconfirmed: false,
      listed: true,
      fit: null,
    }));
    mockMatches({
      matches: [match(1), match(2, { parts: wants, vehicle: { year: 1971 } })],
      yards: [yard(1)],
    });
    const { router } = renderRoute('/');
    const stat = await screen.findByRole('link', { name: 'Cars with several of your parts' });
    expect(stat.closest('div')).toHaveTextContent(/1$/);
    await userEvent.click(stat);
    expect(await cars()).toEqual(['1971 Chevrolet Chevelle']);
    expect(screen.getByText('Could supply 2 of your parts')).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText('Only cars with several of my parts'));
    await waitFor(async () => {
      expect(await cars()).toHaveLength(2);
    });
    expect(router.state.location.search).toBe('');
  });

  it('says so when the feed fails', async () => {
    server.use(
      http.get('*/api/v1/matches', () =>
        HttpResponse.json({ detail: 'Something broke' }, { status: 500 }),
      ),
    );
    renderRoute('/matches');
    expect(await screen.findByRole('alert')).toHaveTextContent('Something broke');
  });
});

it('shows a yard’s plain date as that day in any time zone', () => {
  // Parsed naively, "2026-12-01" is Nov 30 in the evening in Colorado.
  expect(arrivalDay(match(1).vehicle)).toBe('Dec 1');
});

describe('dashboard', () => {
  it('sums things up and links onwards', async () => {
    const [a, b] = [yard(1), yard(2)];
    mockWanted([savedPart(), savedPart({ id: 2, is_active: false })]);
    mockMatches({
      yards: [a, b],
      matches: Array.from({ length: 7 }, (_, i) => match(i + 1, { at: a })),
    });
    renderRoute('/');

    const stat = async (name: string) =>
      (await screen.findByRole('link', { name })).closest('div')?.querySelector('dd')?.textContent;
    expect(await stat('Matching cars')).toBe('7');
    expect(await stat("Parts you're watching for")).toBe('1'); // the paused one doesn't count
    expect(await stat('Yards in range')).toBe('2');

    const latest = screen.getByRole('list', { name: 'Latest matches' });
    expect(within(latest).getAllByRole('heading')).toHaveLength(5);
    const nearest = screen.getByRole('list', { name: 'Nearest yards' });
    expect(nearest).toHaveTextContent('10 mi · 7 matches');
    expect(nearest).toHaveTextContent('20 mi · 0 matches');
  });

  it('starts new users off with their first part', async () => {
    mockWanted([]);
    renderRoute('/');
    expect(await screen.findByRole('link', { name: 'Add your first part' })).toHaveAttribute(
      'href',
      '/wanted/new',
    );
  });

  it('refreshes matches after a part is paused', async () => {
    const wanted = mockWanted([savedPart()]);
    mockMatches({ matches: [match(1)], yards: [yard(1)] });
    renderRoute('/');
    await screen.findByRole('heading', { name: '1970 Chevrolet Chevelle' });

    await userEvent.click(screen.getByRole('link', { name: 'Wanted list' }));
    mockMatches({ yards: [yard(1)] }); // what the server says once it's paused
    await userEvent.click(await screen.findByRole('button', { name: 'Pause' }));
    await screen.findByText('Paused');
    expect(wanted.parts[0]?.is_active).toBe(false);

    await userEvent.click(screen.getByRole('link', { name: 'Dashboard' }));
    expect(await screen.findByText(/Nothing yet/)).toBeInTheDocument();
  });
});
