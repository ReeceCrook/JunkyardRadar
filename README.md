# Junkyard Radar

Get alerted when a donor car for the part you're hunting rolls into a self-service
salvage yard near you.

Save a wanted list ("12-bolt rear end from a 1968–1972 GM A-body"), set your home
location and radius, and Junkyard Radar watches yard inventory and notifies you, in the
app and by email, when a match arrives.

![Dashboard with matching cars and the nearest yards](docs/screenshots/dashboard.png)

> Inventory is simulated: the yards are fictional and no real yard sites are scraped.

## Quick start

You need Docker.

```bash
docker compose up --build   # leave this running
make seed                   # in a second terminal: demo yards, cars and an account
```

Open http://localhost:5173 and sign in as `demo@example.com` with the password `demo-garage`.
The demo account is for local use only, since its password is public. Seeding refuses to
create it when `ENV=prod`.

| | |
|---|---|
| App | http://localhost:5173 |
| Alert emails (caught locally, never delivered) | http://localhost:8025 |
| API docs | http://localhost:8000/api/v1/docs |

The demo account's first alert email arrives within a minute or two.

## What it does

**Wanted list.** Tie a part to the cars it could come from: a platform or a make and model,
with a year range and, optionally, a body style or engine.

![Wanted list with platform and model criteria](docs/screenshots/wanted-list.png)

**Part library.** Record which vehicles carry the same part, and link it to your wanted list to
watch for all of them. Every entry names its source, and each match says who claims it fits and
what to check. You can share a part, and other users then confirm or dispute each vehicle; a
shared claim counts as unconfirmed until two others agree. The library ships with 2025 parts for 1955–74 Chrysler, DeSoto, Dodge and Plymouth cars, 1947–56 Power Wagons, 1960–65 Ramblers and 1978–81 Dodge trucks, read from factory books, plus an invented sample in the demo: see
[where the data can come from](docs/interchange-data.md).

**Number lookup.** Enter the number off a casting, a tag or a parts book to see every car the part
came from, then watch the yards for all of them. Only exact numbers match.

**Matches.** Every car in range that could supply a part, with its yard, row and stock number.
Filter by part or
yard. A car that could supply several of your parts is flagged, and you can list just those.

![Match feed](docs/screenshots/matches.png)

**Map.** Yards within your radius, each showing how many matching cars it has.

**Alerts.** The menu counts matches you haven't seen, and email tells you too. Cars waiting at the same moment go out in one email, each described in full. You
are never alerted twice about the same car.

## Before running it for real

- **Email:** set the `SMTP_*` values and `EMAIL_FROM` (see [.env.example](.env.example)).
- **Map tiles:** the default OpenStreetMap server isn't meant for busy commercial sites. Set
  `VITE_TILE_URL` and `VITE_TILE_ATTRIBUTION` to use another provider.
- **Inventory:** only the simulated source exists. Each real yard needs its own adapter, and its
  terms of service must allow it. See [who to ask](docs/yard-inventory.md).

## Tests

```bash
docker compose up -d db     # the backend tests use a real PostGIS database
make check                  # lint, types and tests (needs uv and Node)
```

## Stack

FastAPI · SQLAlchemy 2 · PostgreSQL 16 + PostGIS · Celery + Redis · React · TypeScript ·
Vite · TanStack Query · Tailwind · Leaflet

See [CLAUDE.md](CLAUDE.md) for architecture, commands and conventions.
