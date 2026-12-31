import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { mockBackend } from '@/test/mockBackend';
import { match, mockMatches, yard } from '@/test/mockMatches';
import { mockWanted, savedPart } from '@/test/mockWanted';
import { renderRoute } from '@/test/render';

beforeEach(() => {
  mockBackend({ loggedIn: true });
  mockWanted([savedPart()]);
});

/** The real Leaflet runs here; jsdom just gives it no size and loads no tiles. */
describe('map page', () => {
  it('marks each yard with its matches and lists the same yards', async () => {
    const [a, b] = [yard(1), yard(2)];
    mockMatches({ yards: [a, b], matches: [match(1, { at: b }), match(2, { at: b })] });
    renderRoute('/map');

    const map = await screen.findByRole('region', { name: 'Map of yards' });
    expect(await within(map).findByTitle('Yard 1')).toHaveTextContent('0');
    expect(within(map).getByTitle('Yard 2')).toHaveTextContent('2');
    expect(within(map).getByRole('link', { name: 'OpenStreetMap' })).toBeInTheDocument();

    const list = screen.getByRole('list', { name: 'Yards' });
    expect(list).toHaveTextContent('Pueblo, CO · 10 mi · 250 cars');
    expect(within(list).getByRole('link', { name: '2 matches' })).toHaveAttribute(
      'href',
      '/matches?yard=yard-2',
    );
  });

  it('selects a yard from the map, by keyboard, or from the list', async () => {
    mockMatches({ yards: [yard(1), yard(2)] });
    renderRoute('/map');
    const map = within(await screen.findByRole('region', { name: 'Map of yards' }));
    const list = within(screen.getByRole('list', { name: 'Yards' }));
    const expectSelected = (name: string) => {
      expect(list.getByRole('button', { pressed: true })).toHaveTextContent(name);
      expect(map.getByRole('button', { pressed: true })).toHaveAccessibleName(
        `${name}, 0 matching cars`,
      );
    };

    await userEvent.click(await map.findByRole('button', { name: /Yard 2/ }));
    expectSelected('Yard 2');

    const pin = map.getByRole('button', { name: /Yard 1/ });
    pin.focus();
    await userEvent.keyboard('{Enter}');
    expectSelected('Yard 1');
    expect(pin).toHaveFocus();

    await userEvent.click(list.getByRole('button', { name: 'Yard 2' }));
    expectSelected('Yard 2');
  });

  it('suggests a wider radius when nothing is in range', async () => {
    mockMatches();
    renderRoute('/map');
    expect(await screen.findByText(/No yards in range yet/)).toBeInTheDocument();
  });
});
