from typing import Any

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.wanted import WantedPartCreate, WantedPartOut, WantedPartUpdate
from app.services import wanted as wanted_service
from app.services.catalog import CatalogIndex

router = APIRouter(prefix="/wanted-parts", tags=["wanted parts"])

Responses = dict[int | str, dict[str, Any]]
_NOT_FOUND: Responses = {404: {"description": "No such wanted part (or not yours)"}}
_INVALID: Responses = {
    422: {"description": "Invalid criteria, e.g. a model outside its build years"}
}


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Wanted part not found")


def _invalid(exc: Exception) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


@router.get("")
def list_wanted_parts(user: CurrentUser, db: DbSession) -> list[WantedPartOut]:
    idx = CatalogIndex.load(db)
    return [WantedPartOut.build(idx, p) for p in wanted_service.list_parts(db, user)]


@router.post("", status_code=status.HTTP_201_CREATED, responses=_INVALID)
def create_wanted_part(body: WantedPartCreate, user: CurrentUser, db: DbSession) -> WantedPartOut:
    idx = CatalogIndex.load(db)
    try:
        part = wanted_service.create_part(
            db,
            user,
            idx,
            name=body.name,
            notes=body.notes,
            is_active=body.is_active,
            criteria=[c.to_input() for c in body.criteria],
            interchange_part_id=body.interchange_part_id,
        )
    except wanted_service.WantedPartValidationError as exc:
        raise _invalid(exc) from None
    return WantedPartOut.build(idx, part)


@router.get("/{part_id}", responses=_NOT_FOUND)
def get_wanted_part(part_id: int, user: CurrentUser, db: DbSession) -> WantedPartOut:
    try:
        part = wanted_service.get_part(db, user, part_id)
    except wanted_service.WantedPartNotFoundError:
        raise _not_found() from None
    return WantedPartOut.build(CatalogIndex.load(db), part)


@router.patch("/{part_id}", responses={**_NOT_FOUND, **_INVALID})
def update_wanted_part(
    part_id: int, body: WantedPartUpdate, user: CurrentUser, db: DbSession
) -> WantedPartOut:
    idx = CatalogIndex.load(db)
    try:
        part = wanted_service.update_part(
            db,
            user,
            idx,
            part_id,
            fields_set=body.model_fields_set,
            name=body.name,
            notes=body.notes,
            is_active=body.is_active,
            criteria=None if body.criteria is None else [c.to_input() for c in body.criteria],
            interchange_part_id=body.interchange_part_id,
        )
    except wanted_service.WantedPartNotFoundError:
        raise _not_found() from None
    except wanted_service.WantedPartValidationError as exc:
        raise _invalid(exc) from None
    return WantedPartOut.build(idx, part)


@router.delete("/{part_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_NOT_FOUND)
def delete_wanted_part(part_id: int, user: CurrentUser, db: DbSession) -> None:
    try:
        wanted_service.delete_part(db, user, part_id)
    except wanted_service.WantedPartNotFoundError:
        raise _not_found() from None
