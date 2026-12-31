from collections.abc import Mapping
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, field_validator

from app.models.interchange import InterchangePart, PartFitment
from app.schemas.catalog import Ref
from app.services import interchange, part_numbers
from app.services.catalog import CatalogIndex
from app.services.interchange import MAX_FITMENTS, Confidence, FitmentInput, SourceKind
from app.services.vehicles import VehicleSpec, describe

_URL: TypeAdapter[HttpUrl] = TypeAdapter(HttpUrl)
Year = Annotated[int, Field(ge=1900, le=2100)]


class FitmentIn(BaseModel):
    """A model and years that carry the part. The source is required."""

    model_config = ConfigDict(str_strip_whitespace=True)

    make_id: int
    model_id: int
    year_start: Year
    year_end: Year
    body_style_id: int | None = None
    source_kind: SourceKind = Field(
        description="factory_book: the maker's parts book lists the same part number. "
        "first_hand: someone swapped or compared it. secondhand: an article, forum or hearsay."
    )
    source: str = Field(min_length=3, max_length=300, description="Book and page, or who and when")
    source_url: str | None = Field(default=None, max_length=500)
    check_note: str | None = Field(
        default=None, max_length=300, description="What year, make and model can't settle"
    )

    @field_validator("source_url")
    @classmethod
    def _web_link(cls, v: str | None) -> str | None:
        """It's shown as a link, so only http(s) will do."""
        if not v:
            return None
        _URL.validate_python(v)
        return v

    @field_validator("check_note")
    @classmethod
    def _blank_is_none(cls, v: str | None) -> str | None:
        return v or None

    def to_input(self) -> FitmentInput:
        return FitmentInput(**self.model_dump())


class InterchangePartIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    part_number: str | None = Field(default=None, max_length=60)
    casting_numbers: str | None = Field(
        default=None, max_length=200, description='Cast or stamped into it. Separate with "/"'
    )
    notes: str | None = Field(default=None, max_length=2000)
    is_public: bool = Field(
        default=False, description="Let every user see it, use it and vote on its fitments"
    )
    fitments: list[FitmentIn] = Field(min_length=1, max_length=MAX_FITMENTS)


class VoteIn(BaseModel):
    fits: bool | None = Field(description="True: it fits. False: it doesn't. Null: no vote")


class FitmentOut(BaseModel):
    id: int
    make: Ref | None = Field(description="Null if the catalog no longer has it")
    model: Ref | None
    year_start: int
    year_end: int
    body_style: Ref | None
    summary: str = Field(description='E.g. "Dodge W100, 1973–1974"')
    source_kind: SourceKind
    confidence: Confidence
    source: str
    source_url: str | None
    check_note: str | None
    confirm_count: int = Field(description="Other users who say it fits")
    dispute_count: int = Field(description="Other users who say it doesn't")
    my_vote: bool | None = Field(description="True: fits. Only filled in by the library endpoints")

    @classmethod
    def build(
        cls,
        idx: CatalogIndex,
        part: InterchangePart,
        f: PartFitment,
        viewer_id: int,
        votes: Mapping[int, bool],
    ) -> Self:
        make, model = idx.makes.get(f.make_id), idx.models.get(f.model_id)
        body = idx.body_styles.get(f.body_style_id) if f.body_style_id else None
        return cls(
            id=f.id,
            make=Ref(id=make.id, name=make.name) if make else None,
            model=Ref(id=model.id, name=model.name) if model else None,
            year_start=f.year_start,
            year_end=f.year_end,
            body_style=Ref(id=body.id, name=body.name) if body else None,
            summary=describe(
                idx,
                VehicleSpec(
                    f.year_start, f.year_end,
                    make_id=f.make_id, model_id=f.model_id, body_style_id=f.body_style_id,
                ),
            ),
            source_kind=f.source_kind,
            confidence=interchange.confidence(part, f, viewer_id),
            source=f.source,
            source_url=interchange.link_for(part, f, viewer_id),
            check_note=f.check_note,
            confirm_count=f.confirm_count,
            dispute_count=f.dispute_count,
            my_vote=votes.get(f.id),
        )  # fmt: skip


class InterchangePartOut(BaseModel):
    id: int
    name: str
    part_number: str | None
    casting_numbers: str | None
    notes: str | None
    is_sample: bool = Field(description="Made up to show the feature: never act on it")
    is_shared: bool = Field(description="From the shared library, so not editable")
    is_mine: bool
    is_public: bool = Field(description="A user shares it with everyone")
    is_retired: bool = Field(description="Withdrawn or no longer shared: matches nothing")
    fitments: list[FitmentOut]

    @classmethod
    def build(
        cls,
        idx: CatalogIndex,
        part: InterchangePart,
        viewer_id: int,
        votes: Mapping[int, bool] | None = None,
    ) -> Self:
        visible = interchange.is_visible_to(part, viewer_id)
        return cls(
            id=part.id,
            name=part.name,
            part_number=part.part_number,
            casting_numbers=part.casting_numbers,
            notes=part.notes if visible else None,
            is_sample=part.is_sample,
            is_shared=part.owner_id is None,
            is_mine=part.owner_id == viewer_id,
            is_public=part.is_public,
            is_retired=not visible,
            fitments=[FitmentOut.build(idx, part, f, viewer_id, votes or {}) for f in part.fitments]
            if visible
            else [],
        )


class VehicleRunOut(BaseModel):
    summary: str = Field(description='Neighbouring years joined, e.g. "Dodge W100, 1972–1974"')
    confidence: Confidence


class NumberMatchOut(BaseModel):
    """A library part that carries the number looked up."""

    part: InterchangePartOut
    matched_on: part_numbers.MatchedOn = Field(
        description="One casting can be finished into different parts, so that's a weaker match"
    )
    matched_number: str
    other_numbers: list[str] = Field(description="The rest of the pair, such as the other side's")
    vehicles: list[VehicleRunOut]

    @classmethod
    def build(
        cls,
        idx: CatalogIndex,
        m: part_numbers.NumberMatch,
        viewer_id: int,
        votes: Mapping[int, bool],
    ) -> Self:
        runs = [
            VehicleRunOut(summary=describe(idx, r.vehicle), confidence=r.confidence)
            for r in part_numbers.vehicle_runs(m.part, viewer_id)
        ]
        return cls(
            part=InterchangePartOut.build(idx, m.part, viewer_id, votes),
            matched_on=m.matched_on,
            matched_number=m.matched_number,
            other_numbers=m.others,
            vehicles=sorted(runs, key=lambda r: r.summary),
        )
