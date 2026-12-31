"""Test fixtures.

Database tests run against a real PostGIS database named `<db>_test` on the same server
as DATABASE_URL (the compose `db` service locally, a service container in CI). It's
created and migrated once per test session. Each test then runs inside a transaction that
is rolled back afterwards, so tests are isolated and leave nothing behind.
"""

import os

from sqlalchemy.engine import make_url

# Point the app at the test database *before* anything reads settings.
_base_url = make_url(
    os.environ.get("DATABASE_URL", "postgresql+psycopg://radar:radar@localhost:5432/radar")
)
TEST_DATABASE_URL = _base_url.set(database=f"{_base_url.database}_test")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL.render_as_string(hide_password=False)
os.environ["ENV"] = "test"

from collections.abc import Callable, Iterator  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Engine, create_engine, select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.db.geo import make_point  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.catalog import Make, Model  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.yard import Yard  # noqa: E402
from app.models.zip_code import ZipCode  # noqa: E402
from app.services.auth import register_user  # noqa: E402
from app.services.catalog_loader import load_catalog  # noqa: E402
from app.services.interchange import FitmentInput  # noqa: E402

get_settings.cache_clear()

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PASSWORD = "correct-horse-battery"


def _ensure_database_exists() -> None:
    admin = create_engine(_base_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": TEST_DATABASE_URL.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{TEST_DATABASE_URL.database}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    _ensure_database_exists()
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    command.upgrade(cfg, "head")
    eng = create_engine(TEST_DATABASE_URL)
    # Reference data, committed once like the schema (the loader is idempotent).
    with Session(eng) as s:
        load_catalog(s)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back after the test.

    `create_savepoint` turns each `session.commit()` in the code under test into a
    SAVEPOINT release, so services behave exactly as in production while the outer
    transaction is never committed.
    """
    conn = engine.connect()
    outer = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        conn.close()


@pytest.fixture
def app() -> FastAPI:
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """HTTP client with no database. For tests that don't touch the DB."""
    with TestClient(app) as c:
        yield c


@pytest.fixture
def api(app: FastAPI, db: Session) -> Iterator[TestClient]:
    """HTTP client whose requests use the test's rolled-back session."""
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


UserFactory = Callable[..., User]


@pytest.fixture
def make_user(db: Session) -> UserFactory:
    counter = iter(range(1, 10_000))

    def _make(email: str | None = None, password: str = DEFAULT_PASSWORD) -> User:
        return register_user(
            db, email=email or f"user{next(counter)}@example.com", password=password
        )

    return _make


@pytest.fixture
def user(make_user: UserFactory) -> User:
    return make_user(email="restorer@example.com")


@pytest.fixture
def auth_headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


@pytest.fixture
def zips(db: Session) -> None:
    """A few real ZIP centroids instead of loading all ~34k."""
    db.add_all(
        [
            ZipCode(
                zip="80921", location=make_point(39.060887, -104.819136)
            ),  # N. Colorado Springs
            ZipCode(zip="80903", location=make_point(38.832813, -104.813789)),  # Downtown COS
            ZipCode(zip="80202", location=make_point(39.751, -104.997)),  # Downtown Denver
        ]
    )
    db.flush()


YardFactory = Callable[..., Yard]


@pytest.fixture
def make_yard(db: Session) -> YardFactory:
    """Create a yard at (lat, lng). Defaults to the fake source with a per-yard seed."""
    counter = iter(range(1, 10_000))

    def _make(
        lat: float = 38.8536,
        lng: float = -104.7180,
        *,
        name: str | None = None,
        source_config: dict[str, Any] | None = None,
        is_active: bool = True,
    ) -> Yard:
        n = next(counter)
        yard = Yard(
            name=name or f"Test Yard {n}",
            slug=f"test-yard-{n}",
            address=f"{n} Test St",
            city="Colorado Springs",
            state="CO",
            postal_code="80915",
            location=make_point(lat, lng),
            source_type="fake",
            source_config=source_config or {"seed": f"test-{n}", "stock_prefix": f"T{n}"},
            is_active=is_active,
        )
        db.add(yard)
        db.commit()  # real yards are committed before ingestion ever sees them
        return yard

    return _make


def model_ids(db: Session, make: str, model: str) -> tuple[int, int]:
    row = db.execute(
        select(Make.id, Model.id).join(Model).where(Make.name == make, Model.name == model)
    ).one()
    return row[0], row[1]


@pytest.fixture
def fits(db: Session) -> Callable[..., FitmentInput]:
    """Test data only: none of these are claims about real parts."""

    def _make(make: str, model: str, start: int, end: int, **extra: Any) -> FitmentInput:
        make_id, model_id = model_ids(db, make, model)
        extra = {"source_kind": "factory_book", "source": "Test book, p. 1", **extra}
        return FitmentInput(make_id, model_id, start, end, **extra)

    return _make


Fits = Callable[..., FitmentInput]
