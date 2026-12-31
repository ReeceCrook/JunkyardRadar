from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.wanted import WantedPart, WantedPartCriterion
from app.schemas.catalog import CoveredModelOut, Ref
from app.schemas.interchange import InterchangePartOut
from app.services import wanted as wanted_service
from app.services.catalog import CatalogIndex
from app.services.vehicles import describe
from app.services.wanted import MAX_CRITERIA_PER_PART, CriterionInput


class CriterionIn(BaseModel):
    """A donor vehicle: a platform, or a make (optionally narrowed to a model), plus years."""

    platform_id: int | None = None
    make_id: int | None = None
    model_id: int | None = None
    year_start: int = Field(ge=1900, le=2100)
    year_end: int = Field(ge=1900, le=2100)
    body_style_id: int | None = None
    engine_id: int | None = None

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if (self.platform_id is None) == (self.make_id is None):
            raise ValueError("choose either a platform or a make")
        if self.model_id is not None and self.make_id is None:
            raise ValueError("a model needs its make")
        if self.year_start > self.year_end:
            raise ValueError("year_start must not be after year_end")
        return self

    def to_input(self) -> CriterionInput:
        return CriterionInput(**self.model_dump())


class _PartFields(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    is_active: bool = True


class WantedPartCreate(_PartFields):
    interchange_part_id: int | None = Field(
        default=None, description="Also match every vehicle this library part fits"
    )
    criteria: list[CriterionIn] = Field(
        default_factory=list,
        max_length=MAX_CRITERIA_PER_PART,
        description="May be empty only with an interchange part",
    )


class WantedPartUpdate(BaseModel):
    """PATCH: send only what changes. `criteria`, if sent, replaces all criteria."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None
    interchange_part_id: int | None = None
    criteria: list[CriterionIn] | None = Field(default=None, max_length=MAX_CRITERIA_PER_PART)


class PlatformRef(Ref):
    code: str


class CriterionOut(BaseModel):
    id: int
    platform: PlatformRef | None
    make: Ref | None
    model: Ref | None
    year_start: int
    year_end: int
    body_style: Ref | None
    engine: Ref | None
    summary: str = Field(description='Readable description, e.g. "GM A-body (RWD), 1968–1972"')
    covers: list[CoveredModelOut] = Field(
        description="Catalog models this criterion matches, clipped to the year range"
    )

    @classmethod
    def build(cls, idx: CatalogIndex, c: WantedPartCriterion) -> Self:
        p = idx.platforms.get(c.platform_id) if c.platform_id else None
        mk = idx.makes.get(c.make_id) if c.make_id else None
        md = idx.models.get(c.model_id) if c.model_id else None
        bs = idx.body_styles.get(c.body_style_id) if c.body_style_id else None
        en = idx.engines.get(c.engine_id) if c.engine_id else None
        return cls(
            id=c.id,
            platform=PlatformRef(id=p.id, name=p.name, code=p.code) if p else None,
            make=Ref(id=mk.id, name=mk.name) if mk else None,
            model=Ref(id=md.id, name=md.name) if md else None,
            year_start=c.year_start,
            year_end=c.year_end,
            body_style=Ref(id=bs.id, name=bs.name) if bs else None,
            engine=Ref(id=en.id, name=en.name) if en else None,
            summary=describe(idx, c),
            covers=[
                CoveredModelOut.model_validate(cm, from_attributes=True)
                for cm in wanted_service.coverage(idx, c)
            ],
        )


class WantedPartOut(BaseModel):
    id: int
    name: str
    notes: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    criteria: list[CriterionOut]
    interchange_part: InterchangePartOut | None

    @classmethod
    def build(cls, idx: CatalogIndex, part: WantedPart) -> Self:
        return cls(
            id=part.id,
            name=part.name,
            notes=part.notes,
            is_active=part.is_active,
            created_at=part.created_at,
            updated_at=part.updated_at,
            criteria=[CriterionOut.build(idx, c) for c in part.criteria],
            interchange_part=InterchangePartOut.build(idx, part.interchange_part, part.user_id)
            if part.interchange_part
            else None,
        )
