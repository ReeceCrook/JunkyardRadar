import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { mockBackend } from '@/test/mockBackend';
import { mockWanted, savedPart } from '@/test/mockWanted';
import { renderRoute } from '@/test/render';

import { membersInRange, toCriterionIn } from './criterionDraft';

beforeEach(() => {
  mockBackend({ loggedIn: true });
});

function vehicle(n: number) {
  return within(screen.getByRole('group', { name: `Vehicle ${String(n)}` }));
}

describe('wanted list page', () => {
  it('shows an empty state with a call to action', async () => {
    mockWanted([]);
    renderRoute('/wanted');
    expect(await screen.findByText(/Nothing on your list yet/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Add your first part' })).toHaveAttribute(
      'href',
      '/wanted/new',
    );
  });

  it('lists parts with their criteria and covered models', async () => {
    mockWanted([savedPart()]);
    renderRoute('/wanted');
    expect(await screen.findByRole('heading', { name: '12-bolt rear end' })).toBeInTheDocument();
    expect(screen.getByText('GM A-body (RWD), 1968–1972')).toBeInTheDocument();
    expect(screen.getByText(/Chevelle, Monte Carlo, GTO/)).toBeInTheDocument();
  });

  it('pauses and resumes a part', async () => {
    const backend = mockWanted([savedPart()]);
    renderRoute('/wanted');
    await userEvent.click(await screen.findByRole('button', { name: 'Pause' }));
    expect(await screen.findByText('Paused')).toBeInTheDocument();
    expect(backend.requests.at(-1)).toEqual({ method: 'PATCH', body: { is_active: false } });
    await userEvent.click(screen.getByRole('button', { name: 'Resume' }));
    await waitFor(() => {
      expect(screen.queryByText('Paused')).not.toBeInTheDocument();
    });
  });

  it('deletes a part only after confirmation', async () => {
    const backend = mockWanted([savedPart()]);
    const confirm = vi.spyOn(window, 'confirm');
    renderRoute('/wanted');

    confirm.mockReturnValueOnce(false);
    await userEvent.click(await screen.findByRole('button', { name: 'Delete' }));
    expect(backend.parts).toHaveLength(1);

    confirm.mockReturnValueOnce(true);
    await userEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(await screen.findByText(/Nothing on your list yet/)).toBeInTheDocument();
    expect(backend.parts).toHaveLength(0);
  });
});

describe('creating a wanted part', () => {
  it('builds a platform criterion with year prefill and a live preview', async () => {
    const backend = mockWanted([]);
    const { router } = renderRoute('/wanted/new');

    await userEvent.type(await screen.findByLabelText('Part name'), '12-bolt rear end');
    const v1 = vehicle(1);
    await userEvent.selectOptions(
      await v1.findByLabelText('Platform'),
      await v1.findByRole('option', { name: 'GM A-body (RWD) (1964–1977)' }),
    );
    // Years prefill from the platform; narrow them.
    expect(v1.getByLabelText('From year')).toHaveValue('1964');
    await userEvent.clear(v1.getByLabelText('From year'));
    await userEvent.type(v1.getByLabelText('From year'), '1968');
    await userEvent.clear(v1.getByLabelText('To year'));
    await userEvent.type(v1.getByLabelText('To year'), '1972');
    expect(
      v1.getByText(/Chevrolet Chevelle 1968–1972, Chevrolet Monte Carlo 1970–1972/),
    ).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Save part' }));

    expect(await screen.findByRole('heading', { name: '12-bolt rear end' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/wanted');
    expect(backend.requests[0]).toEqual({
      method: 'POST',
      body: {
        name: '12-bolt rear end',
        notes: null,
        is_active: true,
        interchange_part_id: null,
        criteria: [{ platform_id: 1, year_start: 1968, year_end: 1972, body_style_id: null }],
      },
    });
  });

  it('builds make/model criteria, adds and removes vehicles', async () => {
    const backend = mockWanted([]);
    renderRoute('/wanted/new');
    await userEvent.type(await screen.findByLabelText('Part name'), 'Hood hinges');

    const v1 = vehicle(1);
    await userEvent.click(v1.getByLabelText('By make & model'));
    await userEvent.selectOptions(await v1.findByLabelText('Make'), 'Chevrolet');
    await userEvent.selectOptions(
      v1.getByLabelText('Model'),
      await v1.findByRole('option', { name: 'Chevelle (1964–1977)' }),
    );
    expect(v1.getByText(/Chevrolet Chevelle \(built 1964–1977\)/)).toBeInTheDocument();
    await userEvent.selectOptions(v1.getByLabelText('Body style (optional)'), '2-door hardtop');

    await userEvent.click(screen.getByRole('button', { name: '+ Add another vehicle' }));
    await userEvent.click(screen.getByRole('button', { name: '+ Add another vehicle' }));
    await userEvent.click(vehicle(3).getByRole('button', { name: 'Remove vehicle 3' }));
    const v2 = vehicle(2);
    await userEvent.click(v2.getByLabelText('By make & model'));
    await userEvent.selectOptions(await v2.findByLabelText('Make'), 'Ford');
    expect(v2.getByText('Any Ford model')).toBeInTheDocument();
    await userEvent.type(v2.getByLabelText('From year'), '1979');
    await userEvent.type(v2.getByLabelText('To year'), '1986');

    await userEvent.click(screen.getByRole('button', { name: 'Save part' }));
    await screen.findByRole('heading', { name: 'Hood hinges' });
    expect(backend.requests[0]?.body).toMatchObject({
      criteria: [
        { make_id: 1, model_id: 10, year_start: 1964, year_end: 1977, body_style_id: 1 },
        { make_id: 2, model_id: null, year_start: 1979, year_end: 1986, body_style_id: null },
      ],
    });
  });

  it('checks the form before sending and shows server errors', async () => {
    const backend = mockWanted([]);
    renderRoute('/wanted/new');
    await userEvent.type(await screen.findByLabelText('Part name'), 'Camaro hood');
    await userEvent.click(screen.getByRole('button', { name: 'Save part' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Vehicle 1: choose a platform');
    expect(backend.requests).toHaveLength(0);

    const v1 = vehicle(1);
    await userEvent.click(v1.getByLabelText('By make & model'));
    await userEvent.selectOptions(await v1.findByLabelText('Make'), 'Chevrolet');
    await userEvent.selectOptions(
      v1.getByLabelText('Model'),
      await v1.findByRole('option', { name: /Camaro/ }),
    );
    await userEvent.clear(v1.getByLabelText('From year'));
    await userEvent.type(v1.getByLabelText('From year'), '1960');
    await userEvent.clear(v1.getByLabelText('To year'));
    await userEvent.type(v1.getByLabelText('To year'), '1965');
    // The preview warns before saving; the server (which also knows production gaps) on save.
    expect(v1.getByText(/The Camaro wasn't built in those years/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Save part' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      "the Chevrolet Camaro wasn't built in 1960–1965 (built 1967–2002, 2010–2024)",
    );
  });
});

describe('editing a wanted part', () => {
  it('prefills the form and saves changes', async () => {
    const backend = mockWanted([savedPart()]);
    renderRoute('/wanted/1');

    const name = await screen.findByLabelText('Part name');
    expect(name).toHaveValue('12-bolt rear end');
    const v1 = vehicle(1);
    expect(await v1.findByLabelText('Platform')).toHaveValue('1');
    expect(v1.getByLabelText('From year')).toHaveValue('1968');

    await userEvent.clear(name);
    await userEvent.type(name, '10-bolt rear end');
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }));

    expect(await screen.findByRole('heading', { name: '10-bolt rear end' })).toBeInTheDocument();
    expect(backend.requests[0]).toMatchObject({
      method: 'PATCH',
      body: { name: '10-bolt rear end', notes: '3.73 gears preferred' },
    });
  });

  it('shows not-found for a missing part', async () => {
    mockWanted([]);
    renderRoute('/wanted/999');
    expect(await screen.findByRole('heading', { name: 'Nothing in this row' })).toBeInTheDocument();
  });
});

describe('criterion draft helpers', () => {
  it('clips platform members to the chosen years', () => {
    const platform = {
      id: 1, code: 'GM-A', name: 'GM A-body', manufacturer_group: 'GM', notes: null,
      year_start: 1964, year_end: 1977,
      members: [
        { make: 'Chevrolet', model: 'Chevelle', year_start: 1964, year_end: 1972 },
        { make: 'Chevrolet', model: 'Chevelle', year_start: 1973, year_end: 1977 },
        { make: 'Chevrolet', model: 'Monte Carlo', year_start: 1970, year_end: 1977 },
      ],
    }; // prettier-ignore
    expect(membersInRange(platform, 1968, 1972)).toEqual([
      { label: 'Chevrolet Chevelle', from: 1968, to: 1972 },
      { label: 'Chevrolet Monte Carlo', from: 1970, to: 1972 },
    ]);
    expect(membersInRange(platform, 1980, 1985)).toEqual([]);
  });

  it('rejects incomplete drafts with a readable message', () => {
    const base = {
      key: 'k', mode: 'make' as const, platformId: null, makeId: 1, modelId: null,
      yearStart: '1970', yearEnd: '1972', bodyStyleId: null,
    }; // prettier-ignore
    expect(toCriterionIn({ ...base, makeId: null }, 2)).toBe('Vehicle 2: choose a make');
    expect(toCriterionIn({ ...base, yearStart: '70' }, 1)).toBe(
      'Vehicle 1: enter four-digit years',
    );
    expect(toCriterionIn({ ...base, yearStart: '1975' }, 1)).toMatch(/must not be after/);
    expect(toCriterionIn(base, 1)).toEqual({
      make_id: 1, model_id: null, year_start: 1970, year_end: 1972, body_style_id: null,
    }); // prettier-ignore
  });
});
