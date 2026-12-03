"""Seed demo data and run a first ingestion so yards have inventory immediately.

Usage: uv run python -m scripts.seed   (or `make seed` with compose running)
"""

from app.db.session import get_sessionmaker
from app.services.demo_seed import seed_demo_yards
from app.services.ingestion import ingest_yard


def main() -> None:
    with get_sessionmaker()() as db:
        yards = seed_demo_yards(db)
        print(f"seeded {len(yards)} fictional yards")
        for yard in yards:
            r = ingest_yard(db, yard.id)
            print(f"  {yard.name:<30} {r.status:<9} seen={r.seen} new={r.new} removed={r.removed}")


if __name__ == "__main__":
    main()
