"""Convert a Census ZCTA Gazetteer file into the compact CSV we commit.

Source (public domain, US Census Bureau):
  https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_zcta_national.zip

Usage: uv run python -m scripts.build_zip_data <path/to/2024_Gaz_zcta_national.txt>
Writes data/zcta_centroids.csv.gz with columns: zip,lat,lng
"""

import csv
import gzip
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "zcta_centroids.csv.gz"


def main(argv: list[str]) -> None:
    src = Path(argv[1])
    rows: list[tuple[str, str, str]] = []
    with src.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for raw in reader:
            row = {k.strip(): v.strip() for k, v in raw.items()}  # trailing whitespace in header
            zip_code, lat, lng = row["GEOID"], row["INTPTLAT"], row["INTPTLONG"]
            if len(zip_code) != 5 or not zip_code.isdigit():
                raise ValueError(f"unexpected ZCTA {zip_code!r}")
            float(lat), float(lng)  # validate
            rows.append((zip_code, lat, lng))

    rows.sort()
    OUT.parent.mkdir(exist_ok=True)
    # mtime=0 makes the gzip byte-for-byte reproducible.
    with (
        OUT.open("wb") as raw_out,
        gzip.GzipFile(fileobj=raw_out, mode="wb", mtime=0) as gz,
    ):
        gz.write(b"zip,lat,lng\n")
        gz.write("".join(f"{z},{la},{ln}\n" for z, la, ln in rows).encode())
    print(f"wrote {len(rows)} ZIPs to {OUT}")


if __name__ == "__main__":
    main(sys.argv)
