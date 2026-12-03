"""Write the OpenAPI schema to a file without running a server.

Usage: uv run python -m scripts.export_openapi ../frontend/openapi.json
"""

import json
import sys
from pathlib import Path

from app.main import create_app


def main(argv: list[str]) -> None:
    out = Path(argv[1]) if len(argv) > 1 else Path("openapi.json")
    schema = create_app().openapi()
    out.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main(sys.argv)
