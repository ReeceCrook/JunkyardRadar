"""Seed fictional demo yards. Idempotent: upserts by slug.

M7 extends this with a demo user and wanted list.
"""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.geo import make_point
from app.models.yard import Yard
from app.sources.fake.adapter import FakeYardAdapter

DEMO_YARDS_PATH = Path(__file__).resolve().parents[2] / "data" / "demo_yards.yaml"


class DemoYard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    slug: str
    address: str
    city: str
    state: str = Field(min_length=2, max_length=2)
    postal_code: str
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    source: dict[str, Any]


def seed_demo_yards(db: Session, path: Path = DEMO_YARDS_PATH) -> list[Yard]:
    with path.open(encoding="utf-8") as f:
        specs = [DemoYard.model_validate(y) for y in yaml.safe_load(f)["yards"]]

    yards = []
    for spec in specs:
        FakeYardAdapter(spec.source)  # validate config early; raises SourceError if bad
        yard = db.scalar(select(Yard).where(Yard.slug == spec.slug)) or Yard(slug=spec.slug)
        yard.name = spec.name
        yard.address, yard.city, yard.state = spec.address, spec.city, spec.state
        yard.postal_code = spec.postal_code
        yard.location = make_point(spec.lat, spec.lng)
        yard.source_type = FakeYardAdapter.source_type
        yard.source_config = spec.source
        yard.is_active = True
        db.add(yard)
        yards.append(yard)
    db.commit()
    return yards
