"""Seed demo yards, ingest them so they have inventory immediately, and add a demo user.

Usage: uv run python -m scripts.seed   (or `make seed` with compose running)
"""

from app.db.session import get_sessionmaker
from app.services.demo_seed import read_demo_user, seed_demo_user, seed_demo_yards
from app.services.ingestion import ingest_yard
from app.services.interchange_loader import load_samples


def main() -> None:
    with get_sessionmaker()() as db:
        yards = seed_demo_yards(db)
        print(f"seeded {len(yards)} fictional yards")
        for yard in yards:
            r = ingest_yard(db, yard.id)
            print(f"  {yard.name:<30} {r.status:<9} seen={r.seen} new={r.new} removed={r.removed}")
        print(f"loaded {load_samples(db)} sample library parts (invented, and labelled so)")
        if seed_demo_user(db) is None:
            print("no demo user: this is a production environment")
        else:
            demo = read_demo_user()
            print(f"demo user: sign in as {demo.email} with password {demo.password}")


if __name__ == "__main__":
    main()
