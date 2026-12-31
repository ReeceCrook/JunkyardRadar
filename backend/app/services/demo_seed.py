"""Seed fictional demo yards and a demo user with a wanted list. Idempotent."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.geo import make_point
from app.models.catalog import BodyStyle, Make, Model, Platform
from app.models.interchange import InterchangePart
from app.models.user import User
from app.models.yard import Yard, YardVehicle
from app.services import users, wanted
from app.services.auth import register_user
from app.services.catalog import CatalogIndex
from app.services.interchange_loader import load_samples
from app.services.wanted import CriterionInput
from app.sources.fake.adapter import FakeYardAdapter

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DEMO_YARDS_PATH = DATA_DIR / "demo_yards.yaml"
DEMO_USER_PATH = DATA_DIR / "demo_user.yaml"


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
    db.flush()
    # A yard that was closed or has moved may suit different users now. Rematching is cheap
    # and never alerts anyone twice.
    db.execute(
        update(YardVehicle)
        .where(YardVehicle.yard_id.in_([y.id for y in yards]))
        .values(matched_at=None)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return yards


class DemoVehicle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    years: tuple[int, int]
    platform: str | None = None
    make: str | None = None
    model: str | None = None
    body_style: str | None = None

    def to_criterion(self, db: Session) -> CriterionInput:
        """Look the names up. `.one()` fails loudly on a name the catalog doesn't have."""
        make_id = self.make and db.scalars(select(Make.id).where(Make.name == self.make)).one()
        return CriterionInput(
            *self.years,
            platform_id=db.scalars(select(Platform.id).where(Platform.code == self.platform)).one()
            if self.platform
            else None,
            make_id=make_id or None,
            model_id=db.scalars(
                select(Model.id).where(Model.make_id == make_id, Model.name == self.model)
            ).one()
            if self.model
            else None,
            body_style_id=db.scalars(
                select(BodyStyle.id).where(BodyStyle.code == self.body_style)
            ).one()
            if self.body_style
            else None,
        )


class DemoPart(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    notes: str | None = None
    is_active: bool = True
    vehicles: list[DemoVehicle] = Field(default_factory=list)
    #: Slug of a part in interchange_sample.yaml.
    sample_part: str | None = None


class DemoUser(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str
    display_name: str
    zip: str
    radius_miles: float
    wanted_parts: list[DemoPart]


def read_demo_user(path: Path = DEMO_USER_PATH) -> DemoUser:
    with path.open(encoding="utf-8") as f:
        return DemoUser.model_validate(yaml.safe_load(f))


def seed_demo_user(db: Session, spec: DemoUser | None = None) -> User | None:
    """Create the demo user, or leave an existing one as it is: people edit it to try things.

    Returns None in production, where an account with a public password would be a way in.
    """
    if get_settings().env == "prod":
        return None
    spec = spec or read_demo_user()
    existing = db.scalar(select(User).where(User.email == spec.email))
    if existing is not None:
        return existing
    # Resolve everything first, so a bad name doesn't leave a half-made account behind.
    criteria = [[v.to_criterion(db) for v in part.vehicles] for part in spec.wanted_parts]
    users.lookup_zip(db, spec.zip)
    load_samples(db)
    sample_ids = {
        slug: db.scalars(select(InterchangePart.id).where(InterchangePart.slug == slug)).one()
        for slug in {p.sample_part for p in spec.wanted_parts}
        if slug is not None
    }

    user = register_user(
        db, email=spec.email, password=spec.password, display_name=spec.display_name
    )
    users.set_location(db, user, radius_miles=spec.radius_miles, zip_code=spec.zip)
    idx = CatalogIndex.load(db)
    # The list shows the newest part first, so add them in reverse to keep the file's order.
    for part, vehicles in reversed(list(zip(spec.wanted_parts, criteria, strict=True))):
        wanted.create_part(
            db, user, idx,
            name=part.name, notes=part.notes, is_active=part.is_active, criteria=vehicles,
            interchange_part_id=sample_ids.get(part.sample_part) if part.sample_part else None,
        )  # fmt: skip
    return user
