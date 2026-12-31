import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { mockBackend } from '@/test/mockBackend';
import { match, mockMatches } from '@/test/mockMatches';
import { libraryPart, mockWanted, savedPart } from '@/test/mockWanted';
import { renderRoute } from '@/test/render';

beforeEach(() => {
  mockBackend({ loggedIn: true });
});

const vehicle = (n: number) => within(screen.getByRole('group', { name: `Vehicle ${String(n)}` }));

describe('library page', () => {
  it('shows each vehicle with its source, how sure it is and what to check', async () => {
    mockWanted([], [libraryPart()]);
    renderRoute('/library');
    const list = await screen.findByRole('list', { name: 'Vehicles with Rear axle' });
    expect(list).toHaveTextContent('Chevrolet Chevelle, 1970–1972');
    expect(list).toHaveTextContent('Factory parts book');
    expect(list).toHaveTextContent('Source: Test book, p. 1');
    expect(list).toHaveTextContent('Check on the car: Lug count');
  });

  it('finds parts by name and vehicle, a page at a time', async () => {
    const many = Array.from({ length: 25 }, (_, i) =>
      libraryPart({ id: 100 + i, name: `Shaft ${String(i)}` }),
    );
    mockWanted([], [libraryPart({ name: 'Steering knuckle' }), ...many]);
    renderRoute('/library');
    expect(await screen.findByText('26 parts')).toBeInTheDocument();
    expect(screen.getAllByRole('heading', { level: 2 })).toHaveLength(20);
    await userEvent.click(screen.getByRole('button', { name: 'Show more' }));
    expect(screen.getAllByRole('heading', { level: 2 })).toHaveLength(26);
    await userEvent.type(screen.getByLabelText(/^Search/), 'chevelle knuckle');
    expect(screen.getByText('1 part')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Steering knuckle' })).toBeInTheDocument();
  });

  it('gives the reason once for vehicles that share it', async () => {
    const [f] = libraryPart().fitments;
    if (!f) throw new Error('no fitment');
    const other = { ...f, id: 501, summary: 'Chevrolet Malibu, 1972' };
    mockWanted([], [libraryPart({ fitments: [f, other] })]);
    renderRoute('/library');
    expect(
      await screen.findByText('Chevrolet Chevelle, 1970–1972; Chevrolet Malibu, 1972'),
    ).toBeInTheDocument();
    expect(screen.getAllByText('Factory parts book')).toHaveLength(1);
  });

  it('labels samples and offers no way to edit shared parts', async () => {
    const [fitment] = libraryPart().fitments;
    if (!fitment) throw new Error('no fitment');
    const sample = { ...fitment, confidence: 'sample' as const };
    mockWanted(
      [],
      [libraryPart({ is_shared: true, is_mine: false, is_sample: true, fitments: [sample] })],
    );
    renderRoute('/library');
    expect(await screen.findByText('Sample data, not real')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Edit' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete' })).not.toBeInTheDocument();
  });

  it('says why a part in use can’t be deleted', async () => {
    mockWanted([], [libraryPart()]);
    vi.spyOn(window, 'confirm').mockReturnValueOnce(true);
    renderRoute('/library');
    await userEvent.click(await screen.findByRole('button', { name: 'Delete' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Still used on your wanted list');
  });

  it('adds a part, insisting on a source for every vehicle', async () => {
    const backend = mockWanted([], []);
    const { router } = renderRoute('/library/new');
    await userEvent.type(await screen.findByLabelText('Part name'), 'Rear axle');
    const v1 = vehicle(1);
    await userEvent.selectOptions(await v1.findByLabelText('Make'), 'Chevrolet');
    await userEvent.selectOptions(
      v1.getByLabelText('Model'),
      await v1.findByRole('option', { name: 'Chevelle (1964–1977)' }),
    );
    await userEvent.type(v1.getByLabelText('From year'), '1970');
    await userEvent.type(v1.getByLabelText('To year'), '1972');
    await userEvent.click(screen.getByRole('button', { name: 'Save to library' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('choose how you know it fits');

    await userEvent.selectOptions(v1.getByLabelText('How do you know it fits?'), 'factory_book');
    await userEvent.click(screen.getByRole('button', { name: 'Save to library' }));
    expect(screen.getByRole('alert')).toHaveTextContent('say where that comes from');
    expect(backend.requests).toHaveLength(0);

    await userEvent.type(v1.getByLabelText('Source'), 'Test book, p. 1');
    await userEvent.click(screen.getByRole('button', { name: '+ Add another vehicle' }));
    expect(vehicle(2).getByLabelText('Source')).toHaveValue('Test book, p. 1');
    await userEvent.click(vehicle(2).getByRole('button', { name: 'Remove vehicle 2' }));
    await userEvent.click(screen.getByRole('button', { name: 'Save to library' }));

    await screen.findByRole('heading', { name: 'Part library' });
    expect(router.state.location.pathname).toBe('/library');
    expect(backend.requests[0]?.body).toMatchObject({
      name: 'Rear axle',
      fitments: [
        { make_id: 1, model_id: 10, year_start: 1970, year_end: 1972,
          source_kind: 'factory_book', source: 'Test book, p. 1', check_note: null },
      ],
    }); // prettier-ignore
  });

  it('edits a part without losing anything', async () => {
    const backend = mockWanted([], [libraryPart()]);
    renderRoute('/library/50');
    expect(await screen.findByLabelText('Part name')).toHaveValue('Rear axle');
    await screen.findByRole('option', { name: 'Chevelle (1964–1977)' });
    await userEvent.click(screen.getByRole('button', { name: 'Save to library' }));
    await screen.findByRole('heading', { name: 'Part library' });
    expect(backend.requests[0]).toMatchObject({
      method: 'PUT',
      body: { part_number: '123', fitments: [{ model_id: 10, check_note: 'Lug count' }] },
    });
  });
});

describe('sharing', () => {
  it('is off unless chosen', async () => {
    const backend = mockWanted([], [libraryPart()]);
    renderRoute('/library/50');
    const share = await screen.findByLabelText('Share with other users');
    expect(share).not.toBeChecked();
    await screen.findByRole('option', { name: 'Chevelle (1964–1977)' });
    await userEvent.click(share);
    await userEvent.click(screen.getByRole('button', { name: 'Save to library' }));
    await screen.findByRole('heading', { name: 'Part library' });
    expect(backend.requests[0]?.body).toMatchObject({ is_public: true });
  });

  it('lets others vote on a fit and take the vote back, but not edit it', async () => {
    const backend = mockWanted([], [libraryPart({ is_public: true, is_mine: false })]);
    renderRoute('/library');
    expect(await screen.findByText('Shared by a user')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Edit' })).not.toBeInTheDocument();
    const fits = () => screen.getByRole('button', { name: /^It fits: Chevrolet Chevelle/ });
    await userEvent.click(fits());
    expect(await screen.findByText(/1 say it fits/)).toBeInTheDocument();
    expect(fits()).toHaveAttribute('aria-pressed', 'true');
    await userEvent.click(fits());
    expect(await screen.findByText(/0 say it fits/)).toBeInTheDocument();
    expect(backend.requests.map((r) => r.body)).toEqual([{ fits: true }, { fits: null }]);
  });

  it('shows the owner the votes without letting them vote', async () => {
    mockWanted([], [libraryPart({ is_public: true })]);
    renderRoute('/library');
    expect(await screen.findByText('You share this')).toBeInTheDocument();
    expect(screen.getByText(/0 say it fits/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^It fits/ })).not.toBeInTheDocument();
  });
});

describe('using a library part on the wanted list', () => {
  it('is enough by itself', async () => {
    const backend = mockWanted([], [libraryPart()]);
    renderRoute('/wanted/new');
    await userEvent.type(await screen.findByLabelText('Part name'), 'Axle');
    await screen.findByRole('option', { name: 'Rear axle (123)' });
    await userEvent.selectOptions(screen.getByLabelText(/Same part in other vehicles/), '50');
    expect(screen.getByRole('list', { name: 'Also matches' })).toHaveTextContent('Chevelle');
    await userEvent.click(screen.getByRole('button', { name: 'Save part' }));
    expect(await screen.findByText(/Same part in other vehicles: Rear axle/)).toBeInTheDocument();
    expect(backend.requests[0]?.body).toMatchObject({ interchange_part_id: 50, criteria: [] });
  });

  it('is suggested for a vehicle it fits, in years it fits', async () => {
    mockWanted([], [libraryPart()]);
    renderRoute('/wanted/new');
    await screen.findByLabelText('Part name');
    const v1 = vehicle(1);
    await userEvent.click(v1.getByLabelText('By make & model'));
    await userEvent.selectOptions(await v1.findByLabelText('Make'), 'Chevrolet');
    await userEvent.type(v1.getByLabelText('From year'), '1973');
    await userEvent.type(v1.getByLabelText('To year'), '1973');
    await userEvent.selectOptions(
      v1.getByLabelText('Model'),
      await v1.findByRole('option', { name: 'Chevelle (1964–1977)' }),
    );
    expect(screen.queryByRole('button', { name: 'Use Rear axle' })).not.toBeInTheDocument();
    await userEvent.clear(v1.getByLabelText('From year'));
    await userEvent.type(v1.getByLabelText('From year'), '1972');
    await userEvent.click(screen.getByRole('button', { name: 'Use Rear axle' }));
    expect(screen.getByRole('list', { name: 'Also matches' })).toBeInTheDocument();
  });

  it('sums up a long list of vehicles', async () => {
    const [fit] = libraryPart().fitments;
    if (!fit) throw new Error('no fitment');
    const fitments = Array.from({ length: 7 }, (_, i) => ({ ...fit, id: 600 + i }));
    mockWanted([savedPart({ interchange_part: libraryPart({ fitments }) })]);
    renderRoute('/wanted');
    expect(await screen.findByText(/Fits 1 model, 1970–1972/)).toBeInTheDocument();
  });

  it('warns when the linked part has been withdrawn', async () => {
    const gone = libraryPart({ is_retired: true, is_shared: true, fitments: [] });
    mockWanted([savedPart({ interchange_part: gone })]);
    renderRoute('/wanted');
    expect(await screen.findByText(/is no longer in the part library/)).toBeInTheDocument();
  });
});

describe('a match that came from the library', () => {
  const fit = {
    part_name: 'Rear axle', confidence: 'low' as const, source: 'A forum',
    source_url: 'https://example.com/a', check_note: null,
  }; // prettier-ignore

  it('says it isn’t a car the user listed, who says it fits and how sure that is', async () => {
    mockWanted([]);
    mockMatches({
      matches: [match(1, { parts: [{ id: 1, name: 'Axle', unconfirmed: false, listed: false, fit }] })],
    }); // prettier-ignore
    renderRoute('/matches');
    expect(
      await screen.findByText(/Not a car you listed.*same Axle \(Rear axle\)/),
    ).toBeInTheDocument();
    expect(screen.getByText('Reported, not confirmed')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'A forum' })).toHaveAttribute('href', fit.source_url);
    expect(screen.getByText(/compare it with yours before you pay/)).toBeInTheDocument();
  });
});
