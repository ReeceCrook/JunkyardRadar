"""The demo data: it loads, matches something, can be repeated, and stays out of production."""

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.user import User
from app.models.wanted import WantedPart
from app.models.yard import YardVehicle
from app.services.auth import authenticate
from app.services.catalog_loader import load_catalog, read_catalog
from app.services.demo_seed import read_demo_user, seed_demo_user, seed_demo_yards
from app.services.ingestion import ingest_yard
from app.services.matches import MatchFilters, list_matches
from app.services.matching import match_pending
from app.services.wanted import list_parts


def test_demo_user_can_sign_in_and_has_matches(db: Session, zips: None) -> None:
    for yard in seed_demo_yards(db):
        ingest_yard(db, yard.id)
    user = seed_demo_user(db)
    assert user is not None

    spec = read_demo_user()
    assert authenticate(db, email=spec.email, password=spec.password).id == user.id
    assert [p.name for p in list_parts(db, user)] == [p.name for p in spec.wanted_parts]
    # The fake inventory shifts with the date, but there should always be something to show.
    _, total = list_matches(db, user, MatchFilters(), limit=1, offset=0)
    assert total > 0


def test_seeding_again_leaves_the_demo_user_alone(db: Session, zips: None) -> None:
    user = seed_demo_user(db)
    assert user is not None
    db.delete(list_parts(db, user)[0])
    db.commit()
    again = seed_demo_user(db)
    assert again is not None and again.id == user.id
    assert len(list_parts(db, user)) == len(read_demo_user().wanted_parts) - 1


def test_no_demo_user_in_production(
    db: Session, zips: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "env", "prod")
    assert seed_demo_user(db) is None
    assert db.scalar(select(func.count(User.id))) == 0


def test_seeding_yards_has_their_cars_matched_again(db: Session) -> None:
    yard = seed_demo_yards(db)[0]
    ingest_yard(db, yard.id)
    match_pending(db)
    yard.is_active = False
    db.commit()
    seed_demo_yards(db)
    unmatched = select(func.count()).where(YardVehicle.matched_at.is_(None))
    assert (db.scalar(unmatched) or 0) > 0


def test_only_a_catalog_change_rechecks_platform_parts(db: Session, zips: None) -> None:
    seed_demo_user(db)
    db.execute(update(WantedPart).values(matched_at=func.now()))
    pending = select(WantedPart.name).where(WantedPart.matched_at.is_(None))

    load_catalog(db)  # runs on every backend start
    assert db.scalars(pending).all() == []

    changed = read_catalog().model_dump(mode="json")
    for make in changed["makes"]:
        for model in make["models"]:
            model["generations"] = [
                {**g, "platform": None} if g["platform"] == "GM-F" else g
                for g in model["generations"]
            ]
    load_catalog(db, type(read_catalog()).model_validate(changed))
    assert set(db.scalars(pending)) == {"12-bolt rear end", "T-5 transmission"}
