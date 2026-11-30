# Junkyard Radar

Get alerted when a donor car for the part you're hunting rolls into a self-service
salvage yard near you.

Save a wanted list ("12-bolt rear end from a 1968–1972 GM A-body"), set your home
location and radius, and Junkyard Radar watches yard inventory and notifies you, in the
app and by email, when a match arrives.

> Status: early development (milestone 1 of 7). Inventory is simulated by a fake yard
> adapter; no real yard sites are scraped.

## Quick start

```bash
docker compose up --build
```

- App: http://localhost:5173
- API docs: http://localhost:8000/api/v1/docs
- Dev mail inbox: http://localhost:8025

## Stack

FastAPI · SQLAlchemy 2 · PostgreSQL 16 + PostGIS · Celery + Redis · React · TypeScript ·
Vite · TanStack Query · Tailwind · Leaflet

See [CLAUDE.md](CLAUDE.md) for architecture, commands and conventions.
