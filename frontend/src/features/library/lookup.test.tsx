import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { mockBackend } from '@/test/mockBackend';
import { libraryPart, mockWanted, savedPart } from '@/test/mockWanted';
import { renderRoute } from '@/test/render';

beforeEach(() => {
  mockBackend({ loggedIn: true });
});

async function lookUp(number: string) {
  await userEvent.type(await screen.findByLabelText('Part, casting or tag number'), number);
  await userEvent.click(screen.getByRole('button', { name: 'Look it up' }));
}

describe('looking up a number', () => {
  const pair = libraryPart({ part_number: '3507-883 / 3507884', casting_numbers: '7654321' });

  it('lists the cars and leads on to watching for them', async () => {
    const backend = mockWanted([], [pair]);
    const { router } = renderRoute('/lookup');
    await lookUp('3507883');
    const cars = await screen.findByRole('list', { name: 'Cars with Rear axle' });
    expect(cars).toHaveTextContent('Chevrolet Chevelle, 1970–1972');
    expect(cars).toHaveTextContent('Factory parts book');
    expect(screen.getByText(/Listed together with 3507884/)).toBeInTheDocument();
    expect(router.state.location.search).toBe('?number=3507883');

    await userEvent.click(screen.getByRole('link', { name: 'Watch the yards for these cars' }));
    expect(await screen.findByLabelText('Part name')).toHaveValue('Rear axle');
    await userEvent.click(screen.getByRole('button', { name: 'Save part' }));
    await screen.findByRole('heading', { name: 'Wanted list' });
    expect(backend.requests[0]?.body).toMatchObject({ interchange_part_id: 50, criteria: [] });
  });

  it('warns that a casting number is a weaker match', async () => {
    mockWanted([], [pair]);
    renderRoute('/lookup?number=7654321');
    expect(await screen.findByText(/One casting can be machined into several/)).toHaveTextContent(
      'look for part number 3507-883 / 3507884',
    );
  });

  it('says plainly when a number isn’t recorded, without suggesting a near miss', async () => {
    mockWanted([], [pair]);
    renderRoute('/lookup?number=3507885');
    expect(await screen.findByText('3507885 isn’t in the part library.', { normalizer: (s) => s.replace("'", '’') })).toBeInTheDocument(); // prettier-ignore
    expect(screen.queryByText('Rear axle')).not.toBeInTheDocument();
  });

  it('says why a short number is refused', async () => {
    mockWanted([], [pair]);
    renderRoute('/lookup?number=35');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter the whole number');
  });

  it('points to the wanted part that already covers it', async () => {
    mockWanted([savedPart({ interchange_part: pair })], [pair]);
    renderRoute('/lookup?number=3507884');
    expect(await screen.findByRole('link', { name: 'On your wanted list' })).toHaveAttribute(
      'href',
      '/wanted/1',
    );
  });
});
