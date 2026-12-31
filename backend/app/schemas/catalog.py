from pydantic import BaseModel


class Ref(BaseModel):
    id: int
    name: str


class MakeOut(BaseModel):
    id: int
    name: str


class ModelOut(BaseModel):
    id: int
    make_id: int
    name: str
    year_start: int | None
    year_end: int | None  # None = still in production
    platform_codes: list[str]


class PlatformMember(BaseModel):
    make: str
    model: str
    year_start: int
    year_end: int | None


class PlatformOut(BaseModel):
    id: int
    code: str
    name: str
    manufacturer_group: str
    notes: str | None
    year_start: int | None
    year_end: int | None
    members: list[PlatformMember]


class BodyStyleOut(BaseModel):
    id: int
    code: str
    name: str


class EngineOut(BaseModel):
    id: int
    code: str
    name: str
    family: str | None


class CoveredModelOut(BaseModel):
    make_id: int
    make: str
    model_id: int
    model: str
    year_start: int
    year_end: int
