"""Load ZIP centroids into `zip_codes`. Idempotent and fast to re-run.

Usage: uv run python -m scripts.load_zip_codes
Runs automatically when the backend container starts (after migrations).
"""

import csv
import gzip
import io
from pathlib import Path

import psycopg
from sqlalchemy import Connection, text

from app.db.session import get_engine

DATA = Path(__file__).resolve().parent.parent / "data" / "zcta_centroids.csv.gz"


def load_zip_codes(conn: Connection, path: Path = DATA) -> int:
    """Upsert every row from `path`. Returns the number of rows in the file."""
    with gzip.open(path, "rt", newline="") as f:
        rows = list(csv.DictReader(f))

    existing = conn.execute(text("SELECT count(*) FROM zip_codes")).scalar_one()
    if existing == len(rows):
        return len(rows)

    # COPY into a temp table, then one set-based upsert: ~34k rows in well under a second,
    # versus tens of seconds for row-by-row INSERTs.
    conn.execute(
        text("CREATE TEMP TABLE zip_stage (zip text, lat float8, lng float8) ON COMMIT DROP")
    )
    buf = io.StringIO()
    for r in rows:
        buf.write(f"{r['zip']}\t{r['lat']}\t{r['lng']}\n")
    raw = conn.connection.driver_connection
    if not isinstance(raw, psycopg.Connection):
        raise TypeError("load_zip_codes requires the psycopg driver (it uses COPY)")
    with raw.cursor() as cur, cur.copy("COPY zip_stage (zip, lat, lng) FROM STDIN") as copy:
        copy.write(buf.getvalue())
    conn.execute(
        text(
            """
            INSERT INTO zip_codes (zip, location)
            SELECT zip, ST_SetSRID(ST_MakePoint(lng, lat), 4326)::geography FROM zip_stage
            ON CONFLICT (zip) DO UPDATE SET location = EXCLUDED.location
            """
        )
    )
    return len(rows)


def main() -> None:
    with get_engine().begin() as conn:
        n = load_zip_codes(conn)
    print(f"zip_codes: {n} rows present")


if __name__ == "__main__":
    main()
