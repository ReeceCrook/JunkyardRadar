"""Load the vehicle catalog from data/catalog.yaml. Idempotent; runs on backend start.

Usage: uv run python -m scripts.load_catalog
"""

from app.db.session import get_sessionmaker
from app.services.catalog_loader import load_catalog


def main() -> None:
    with get_sessionmaker()() as db:
        counts = load_catalog(db)
    print("catalog:", ", ".join(f"{v} {k}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
