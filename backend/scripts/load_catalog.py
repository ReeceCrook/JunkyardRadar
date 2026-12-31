"""Load the vehicle catalog and the shared part library from data/. Idempotent.

Runs on backend start.

Usage: uv run python -m scripts.load_catalog
"""

from app.db.session import get_sessionmaker
from app.services.catalog_loader import load_catalog
from app.services.interchange_loader import load_library


def main() -> None:
    with get_sessionmaker()() as db:
        counts = load_catalog(db)
        library = load_library(db)
    print("catalog:", ", ".join(f"{v} {k}" for k, v in counts.items()))
    print("part library:", library, "shared parts")


if __name__ == "__main__":
    main()
