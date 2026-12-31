"""Catalog data integrity and vehicle resolution."""

import pytest
import yaml
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Make, Model, ModelGeneration
from app.services.catalog_loader import CatalogSpec, load_catalog, read_catalog
from app.services.vehicle_resolver import VehicleResolver, normalize_key
from app.sources.fake.adapter import load_inventory_data


@pytest.fixture
def resolver(db: Session) -> VehicleResolver:
    return VehicleResolver.load(db)


def _model(db: Session, make: str, model: str) -> int:
    model_id = db.scalar(select(Model.id).join(Make).where(Make.name == make, Model.name == model))
    assert model_id is not None, f"{make} {model} missing from catalog"
    return model_id


def test_normalize_key_ignores_case_spacing_and_punctuation() -> None:
    assert normalize_key("F-150") == normalize_key("f150") == normalize_key(" F 150 ") == "F150"
    assert normalize_key("'Cuda") == "CUDA"
    assert normalize_key("C/K 1500") == "CK1500"


def test_loader_is_idempotent(db: Session) -> None:
    before = (
        db.scalar(select(func.count(Model.id))),
        db.scalar(select(func.count(ModelGeneration.id))),
    )
    load_catalog(db)
    after = (
        db.scalar(select(func.count(Model.id))),
        db.scalar(select(func.count(ModelGeneration.id))),
    )
    assert before == after


@pytest.mark.parametrize(
    ("raw_make", "raw_model", "year", "expected"),
    [
        ("CHEVY", "CHEVELLE", 1970, ("Chevrolet", "Chevelle")),
        ("Chev", "chevelle", 1970, ("Chevrolet", "Chevelle")),
        # Year-scoped aliases: the same text means different models in different years.
        ("CHEVROLET", "MALIBU", 1970, ("Chevrolet", "Chevelle")),
        ("CHEVROLET", "MALIBU", 1980, ("Chevrolet", "Malibu")),
        ("CHEVROLET", "MALIBU", 2008, ("Chevrolet", "Malibu")),
        ("CHEVROLET", "SILVERADO", 1995, ("Chevrolet", "C/K 1500")),
        ("CHEVROLET", "SILVERADO", 2005, ("Chevrolet", "Silverado 1500")),
        ("CHEVROLET", "BLAZER", 1985, ("Chevrolet", "Blazer")),
        ("CHEVROLET", "BLAZER", 2001, ("Chevrolet", "S-10 Blazer")),
        ("DODGE", "RAM", 1990, ("Dodge", "D150")),
        ("DODGE", "RAM", 2005, ("Dodge", "Ram 1500")),
        ("BUICK", "GS", 1970, ("Buick", "Skylark")),
        # Unscoped aliases and punctuation-insensitivity.
        ("CHEVROLET", "CHEVY II", 1965, ("Chevrolet", "Nova")),
        ("PONTIAC", "TRANS AM", 1978, ("Pontiac", "Firebird")),
        ("FORD", "F150", 2001, ("Ford", "F-150")),
        ("FORD", "CROWN VIC", 2005, ("Ford", "Crown Victoria")),
        ("PLYMOUTH", "'CUDA", 1970, ("Plymouth", "Barracuda")),
        ("OLDS", "4-4-2", 1970, ("Oldsmobile", "442")),
        ("VW", "BUG", 1972, ("Volkswagen", "Beetle")),
        ("MAZDA", "MX5", 1994, ("Mazda", "MX-5 Miata")),
    ],
)
def test_resolves_messy_yard_spellings(
    db: Session,
    resolver: VehicleResolver,
    raw_make: str,
    raw_model: str,
    year: int,
    expected: tuple[str, str],
) -> None:
    res = resolver.resolve(raw_make=raw_make, raw_model=raw_model, year=year, raw_body=None)
    assert res.model_id == _model(db, *expected)


def test_unknown_make_or_model_resolves_to_none(resolver: VehicleResolver) -> None:
    unknown_make = resolver.resolve(raw_make="SATURN", raw_model="ION", year=2005, raw_body=None)
    assert unknown_make.make_id is None and not unknown_make.resolved
    unknown_model = resolver.resolve(
        raw_make="PONTIAC", raw_model="MONTANA", year=2005, raw_body=None
    )
    assert unknown_model.make_id is not None and unknown_model.model_id is None


def test_resolves_body_styles(resolver: VehicleResolver) -> None:
    hardtop = resolver.resolve_body("2DR HT")
    assert hardtop is not None and hardtop == resolver.resolve_body("2 door hardtop")
    assert resolver.resolve_body("SUPERCREW") == resolver.resolve_body("crew cab")
    assert resolver.resolve_body(None) is None
    assert resolver.resolve_body("SPACESHIP") is None


def test_gm_a_body_platform_covers_the_classic_donors(db: Session) -> None:
    """The example from the spec: a 1968–72 GM A-body rear end."""
    rows = db.execute(
        select(Make.name, Model.name)
        .join(Model, Model.make_id == Make.id)
        .join(ModelGeneration, ModelGeneration.model_id == Model.id)
        .where(
            ModelGeneration.platform.has(code="GM-A"),
            ModelGeneration.year_start <= 1972,
            func.coalesce(ModelGeneration.year_end, 9999) >= 1968,
        )
    ).all()
    found = {f"{make} {model}" for make, model in rows}
    assert {"Chevrolet Chevelle", "Pontiac GTO", "Oldsmobile Cutlass", "Buick Skylark"} <= found
    assert "Chevrolet Camaro" not in found  # F-body


# --- data consistency: these guard data/catalog.yaml and the fake inventory ---------


def test_every_fake_inventory_spelling_resolves(resolver: VehicleResolver) -> None:
    """If this fails, either add an alias to catalog.yaml or fix inventory.yaml."""
    problems = []
    for entry in load_inventory_data().vehicles:
        if entry.unresolvable:
            continue
        for year in (entry.years[0], entry.years[1]):
            for make in entry.make:
                for model in entry.model:
                    res = resolver.resolve(raw_make=make, raw_model=model, year=year, raw_body=None)
                    if not res.resolved:
                        problems.append(f"{year} {make} {model}")
            for body in entry.bodies:
                if resolver.resolve_body(body) is None:
                    problems.append(f"body {body!r}")
    assert problems == []


def test_fake_inventory_years_are_real_production_years(
    db: Session, resolver: VehicleResolver
) -> None:
    """Every year the fake can generate must fall inside a catalog generation.

    This is what caught the missing 1996 Wrangler and the US-market 1998 Miata.
    """
    spans: dict[int, list[tuple[int, int]]] = {}
    for g in db.scalars(select(ModelGeneration)):
        spans.setdefault(g.model_id, []).append((g.year_start, g.year_end or 9999))

    problems = []
    for entry in load_inventory_data().vehicles:
        if entry.unresolvable:
            continue
        for year in range(entry.years[0], entry.years[1] + 1):
            res = resolver.resolve(
                raw_make=entry.make[0], raw_model=entry.model[0], year=year, raw_body=None
            )
            assert res.model_id is not None
            if not any(lo <= year <= hi for lo, hi in spans[res.model_id]):
                problems.append(f"{year} {entry.make[0]} {entry.model[0]}")
    assert problems == []


def test_unresolvable_fake_entries_really_are_unknown(resolver: VehicleResolver) -> None:
    for entry in load_inventory_data().vehicles:
        if entry.unresolvable:
            res = resolver.resolve(
                raw_make=entry.make[0], raw_model=entry.model[0], year=entry.years[0], raw_body=None
            )
            assert not res.resolved, f"{entry.make[0]} {entry.model[0]} now resolves; drop the flag"


def test_catalog_rejects_ambiguous_aliases() -> None:
    raw = read_catalog().model_dump(mode="json")

    def with_models(*models: dict[str, object]) -> dict[str, object]:
        return {**raw, "makes": [{"name": "Testmake", "models": list(models)}]}

    gen = [{"years": {"start": 1970, "end": 1980}}]
    with pytest.raises(ValidationError, match="names both"):
        CatalogSpec.model_validate(
            with_models(
                {"name": "Alpha", "aliases": ["SHARED"], "generations": gen},
                {"name": "Beta", "aliases": ["shared"], "generations": gen},
            )
        )
    scoped = [{"name": "X", "years": {"start": 1975, "end": 1985}}]
    with pytest.raises(ValidationError, match="overlaps"):
        CatalogSpec.model_validate(
            with_models(
                {"name": "Alpha", "scoped_aliases": scoped, "generations": gen},
                {"name": "Beta", "scoped_aliases": scoped, "generations": gen},
            )
        )
    with pytest.raises(ValidationError, match="unknown platform"):
        CatalogSpec.model_validate(
            with_models({"name": "Alpha", "generations": [{**gen[0], "platform": "NOPE"}]})
        )


def test_duplicate_scoped_alias_on_one_model_is_rejected() -> None:
    """Review finding: this passed validation and then crashed the loader on startup."""
    raw = read_catalog().model_dump(mode="json")
    gen = [{"years": {"start": 1964, "end": 1977}}]
    dupes = [
        {"name": "MALIBU", "years": {"start": 1964, "end": 1977}},
        {"name": "Malibu", "years": {"start": 1964, "end": 1972}},
    ]
    with pytest.raises(ValidationError, match="overlaps"):
        CatalogSpec.model_validate(
            {
                **raw,
                "makes": [
                    {
                        "name": "Testmake",
                        "models": [{"name": "Alpha", "scoped_aliases": dupes, "generations": gen}],
                    }
                ],
            }
        )


def test_a_model_removed_from_the_yaml_is_retired_and_stops_resolving(db: Session) -> None:
    """Review finding: a renamed model's old row kept capturing yard listings."""
    raw = read_catalog().model_dump(mode="json")
    chevy = next(m for m in raw["makes"] if m["name"] == "Chevrolet")
    chevelle = next(m for m in chevy["models"] if m["name"] == "Chevelle")
    # Rename: "Chevelle" becomes "Chevelle Malibu" (new slug), keeping CHEVELLE as an alias.
    renamed = {**chevelle, "name": "Chevelle Malibu", "aliases": ["CHEVELLE"], "scoped_aliases": []}
    chevy["models"] = [renamed if m is chevelle else m for m in chevy["models"]]
    load_catalog(db, CatalogSpec.model_validate(raw))

    old = db.scalar(
        select(Model).join(Make).where(Make.name == "Chevrolet", Model.name == "Chevelle")
    )
    assert old is not None and old.retired_at is not None
    resolver = VehicleResolver.load(db)
    res = resolver.resolve(raw_make="CHEVY", raw_model="CHEVELLE", year=1970, raw_body=None)
    assert res.model_id == _model(db, "Chevrolet", "Chevelle Malibu")

    load_catalog(db)  # restore the real catalog: the old row comes back to life
    db.refresh(old)
    assert old.retired_at is None


def test_fake_inventory_requires_a_row_section_for_every_make() -> None:
    """Review finding: make strings were hardcoded in the adapter; now they're data."""
    from app.sources.fake.adapter import INVENTORY_PATH, InventoryData

    raw = yaml.safe_load(INVENTORY_PATH.read_text())
    raw["row_sections"] = [s for s in raw["row_sections"] if s["name"] != "Ford"]
    with pytest.raises(ValidationError, match="no row section"):
        InventoryData.model_validate(raw)


def test_production_runs_merge_adjacent_generations_and_show_gaps(db: Session) -> None:
    from app.services.catalog import CatalogIndex

    idx = CatalogIndex.load(db)
    assert idx.model_runs(_model(db, "Chevrolet", "Chevelle")) == "1964–1977"  # 3 gens, adjacent
    assert idx.model_runs(_model(db, "Chevrolet", "Camaro")) == "1967–2002, 2010–2024"  # gap
    assert idx.model_runs(_model(db, "Chevrolet", "Silverado 1500")) == "1999–present"
    # Overlapping generations (1988 was both G-body and W-body) merge cleanly.
    assert idx.model_runs(_model(db, "Oldsmobile", "Cutlass Supreme")) == "1966–1997"
