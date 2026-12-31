"""Catalog endpoints that feed the wanted-part pickers."""

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.catalog import (
    BodyStyleOut,
    EngineOut,
    MakeOut,
    ModelOut,
    PlatformMember,
    PlatformOut,
)
from app.services.catalog import CatalogIndex

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/makes")
def list_makes(_user: CurrentUser, db: DbSession) -> list[MakeOut]:
    idx = CatalogIndex.load(db)
    return sorted((MakeOut(id=m.id, name=m.name) for m in idx.makes.values()), key=lambda m: m.name)


@router.get("/makes/{make_id}/models", responses={404: {"description": "No such make"}})
def list_models(make_id: int, _user: CurrentUser, db: DbSession) -> list[ModelOut]:
    idx = CatalogIndex.load(db)
    if make_id not in idx.makes:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Make not found")
    out = []
    for model in idx.models.values():
        if model.make_id != make_id:
            continue
        start, end = idx.model_span(model.id)
        codes = sorted(
            {
                idx.platforms[g.platform_id].code
                for g in idx.generations_by_model.get(model.id, [])
                if g.platform_id is not None
            }
        )
        out.append(
            ModelOut(
                id=model.id,
                make_id=make_id,
                name=model.name,
                year_start=start,
                year_end=end,
                platform_codes=codes,
            )
        )
    return sorted(out, key=lambda m: m.name)


@router.get("/platforms")
def list_platforms(_user: CurrentUser, db: DbSession) -> list[PlatformOut]:
    idx = CatalogIndex.load(db)
    out = []
    for p in idx.platforms.values():
        start, end = idx.platform_span(p.id)
        members = [
            PlatformMember(
                make=idx.makes[idx.models[g.model_id].make_id].name,
                model=idx.models[g.model_id].name,
                year_start=g.year_start,
                year_end=g.year_end,
            )
            for g in idx.generations_by_platform.get(p.id, [])
        ]
        out.append(
            PlatformOut(
                id=p.id,
                code=p.code,
                name=p.name,
                manufacturer_group=p.manufacturer_group,
                notes=p.notes,
                year_start=start,
                year_end=end,
                members=sorted(members, key=lambda m: (m.make, m.model, m.year_start)),
            )
        )
    return sorted(out, key=lambda p: (p.manufacturer_group, p.year_start or 0, p.name))


@router.get("/body-styles")
def list_body_styles(_user: CurrentUser, db: DbSession) -> list[BodyStyleOut]:
    idx = CatalogIndex.load(db)
    return sorted(
        (BodyStyleOut(id=b.id, code=b.code, name=b.name) for b in idx.body_styles.values()),
        key=lambda b: b.name,
    )


@router.get("/engines")
def list_engines(_user: CurrentUser, db: DbSession) -> list[EngineOut]:
    idx = CatalogIndex.load(db)
    return sorted(
        (
            EngineOut(id=e.id, code=e.code, name=e.name, family=e.family)
            for e in idx.engines.values()
        ),
        key=lambda e: (e.family or "", e.name),
    )
