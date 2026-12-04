# Convenience wrappers. Everything here can also be run by hand; see CLAUDE.md.
.PHONY: up down logs migrate revision seed ingest test test-backend test-frontend lint typecheck fmt gen-api check

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f backend worker beat

migrate:
	docker compose exec backend alembic upgrade head

# Fictional demo yards + a first ingestion (idempotent).
seed:
	docker compose exec backend python -m scripts.seed

# Queue an ingestion of every active yard on the Celery worker now.
ingest:
	docker compose exec backend python -c "from app.worker.tasks import ingest_all_yards; print('queued', ingest_all_yards.delay().get(timeout=30), 'yards')"

# usage: make revision m="add users table"
revision:
	docker compose exec backend alembic revision --autogenerate -m "$(m)"

test: test-backend test-frontend

test-backend:
	cd backend && uv run pytest

test-frontend:
	cd frontend && npm test

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint && npm run format:check

typecheck:
	cd backend && uv run mypy
	cd frontend && npm run typecheck

fmt:
	cd backend && uv run ruff check --fix . && uv run ruff format .
	cd frontend && npm run format

# Regenerate frontend API types after changing any backend schema or route.
gen-api:
	cd backend && uv run python -m scripts.export_openapi ../frontend/openapi.json
	cd frontend && npm run gen:api

# Everything CI runs.
check: lint typecheck test
