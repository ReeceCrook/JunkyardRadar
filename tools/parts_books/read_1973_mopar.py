"""Draft reader for the 1973 Chrysler passenger car parts book (MyMopar scan).

Prints, for each part number on a page, which car-line columns are marked. It is an aid for a
person entering fitments, NOT a loader: it doesn't read the conditions ("w/8 3/4 gear", "except
station wagon"), and it sometimes misreads a digit. See docs/interchange-data.md.

Needs pdftoppm and tesseract, plus numpy, pillow and scipy. Usage:
    python read_1973_mopar.py BOOK.pdf 97 98
"""

import csv
import io
import re
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

DPI = 300
COLUMNS = ["V", "B/J", "L", "R", "W", "P", "D", "C(L,M)", "C(P)", "C(H,S)", "Y"]
# Column centres, as distances left of the part number's right edge, measured at 170 dpi.
OFFSETS = [o * DPI // 170 for o in (570, 528, 485, 443, 400, 358, 316, 274, 232, 191, 149)]


def load(book: str, page: int) -> np.ndarray:
    """The page's ink, without the dots that shade every other column."""
    png = subprocess.run(
        ["pdftoppm", "-r", str(DPI), "-f", str(page), "-l", str(page), "-gray", "-png", book],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    ink = np.array(Image.open(io.BytesIO(png)).convert("L")) < 128
    labels, _ = ndimage.label(ink, np.ones((3, 3)))
    keep = np.bincount(labels.ravel()) >= 45
    keep[0] = False
    return keep[labels]


def part_numbers(ink: np.ndarray) -> list[tuple[int, str]]:
    """(row centre, seven-digit number) for each number in the right-hand column."""
    buf = io.BytesIO()
    Image.fromarray(np.where(ink, 0, 255).astype("uint8")).save(buf, "PNG")
    tsv = subprocess.run(
        ["tesseract", "-", "-", "--psm", "6", "tsv"],
        input=buf.getvalue(), capture_output=True, check=True,
    ).stdout.decode()  # fmt: skip
    rows: dict[float, list[tuple[int, str]]] = {}
    for w in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        x, height = int(w["left"]), int(w["height"])
        if not (w["text"] or "").strip() or x < ink.shape[1] * 0.8 or height >= 70:
            continue
        y = int(w["top"]) + height / 2
        row = next((k for k in rows if abs(k - y) < 16), y)
        rows.setdefault(row, []).append((x, re.sub(r"\D", "", w["text"])))
    joined = [(int(y), "".join(t for _, t in sorted(ws))) for y, ws in sorted(rows.items())]
    return [(y, n) for y, n in joined if len(n) == 7]


def read(book: str, page: int) -> list[tuple[str, list[str], bool]]:
    """(part number, marked columns, whether every column was clearly a mark or a dash)."""
    ink = load(book, page)
    rows = part_numbers(ink)
    if len(rows) < 3:
        return []
    left = int(ink.shape[1] * 0.8)
    right = int(np.median([left + np.flatnonzero(ink[y - 14 : y + 14, left:].any(0))[-1]
                           for y, _ in rows]))  # fmt: skip
    out = []
    for y, number in rows:
        marks, clear = [], True
        for name, offset in zip(COLUMNS, OFFSETS, strict=True):
            ys, _ = np.nonzero(ink[y - 18 : y + 18, right - offset - 30 : right - offset + 30])
            height = int(np.ptp(ys)) + 1 if len(ys) >= 20 else 0
            if height >= 16:
                marks.append(name)
            elif height == 0 or height > 11:
                clear = False
        out.append((number, marks, clear))
    return out


if __name__ == "__main__":
    for p in map(int, sys.argv[2:]):
        for number, marks, clear in read(sys.argv[1], p):
            print(p, number, ",".join(marks) or "none", "" if clear else "UNCLEAR", sep="\t")
