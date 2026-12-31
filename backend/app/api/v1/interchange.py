"""The part library: which vehicles carry the same part, and who says so."""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.interchange import InterchangePartIn, InterchangePartOut, NumberMatchOut, VoteIn
from app.services import interchange, part_numbers
from app.services.catalog import CatalogIndex

router = APIRouter(prefix="/interchange-parts", tags=["interchange"])

Responses = dict[int | str, dict[str, Any]]
_NOT_FOUND: Responses = {404: {"description": "No such part (or not yours)"}}
_READ_ONLY: Responses = {403: {"description": "The shared library can't be edited here"}}
_IN_USE: Responses = {409: {"description": "Still linked from the wanted list"}}


def _http_error(exc: Exception) -> HTTPException:
    match exc:
        case interchange.InterchangePartNotFoundError():
            return HTTPException(status.HTTP_404_NOT_FOUND, "Library part not found")
        case interchange.InterchangePartReadOnlyError():
            return HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Only the person who added a part can change it, and only others can vote on it",
            )
        case interchange.InterchangePartInUseError():
            return HTTPException(status.HTTP_409_CONFLICT, str(exc))
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


_ERRORS = (
    interchange.InterchangePartNotFoundError,
    interchange.InterchangePartReadOnlyError,
    interchange.InterchangePartInUseError,
    interchange.InterchangeValidationError,
)


@router.get("")
def list_interchange_parts(user: CurrentUser, db: DbSession) -> list[InterchangePartOut]:
    idx, votes = CatalogIndex.load(db), interchange.votes_by(db, user)
    return [
        InterchangePartOut.build(idx, p, user.id, votes) for p in interchange.list_visible(db, user)
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_interchange_part(
    body: InterchangePartIn, user: CurrentUser, db: DbSession
) -> InterchangePartOut:
    idx = CatalogIndex.load(db)
    try:
        part = interchange.create_part(
            db, user, idx,
            name=body.name, part_number=body.part_number or None,
            casting_numbers=body.casting_numbers or None, notes=body.notes or None,
            fitments=[f.to_input() for f in body.fitments], is_public=body.is_public,
        )  # fmt: skip
    except _ERRORS as exc:
        raise _http_error(exc) from None
    return InterchangePartOut.build(idx, part, user.id)


@router.get("/by-number")
def look_up_part_number(
    number: Annotated[str, Query(max_length=60, description="Off a casting, tag or parts book")],
    user: CurrentUser,
    db: DbSession,
) -> list[NumberMatchOut]:
    """Library parts with exactly this number, each with the vehicles it came from."""
    try:
        found = part_numbers.lookup(db, user, number)
    except part_numbers.PartNumberError as exc:
        raise _http_error(exc) from None
    idx, votes = CatalogIndex.load(db), interchange.votes_by(db, user)
    return [NumberMatchOut.build(idx, m, user.id, votes) for m in found]


@router.get("/{part_id}", responses=_NOT_FOUND)
def get_interchange_part(part_id: int, user: CurrentUser, db: DbSession) -> InterchangePartOut:
    try:
        part = interchange.get_visible(db, user, part_id)
    except _ERRORS as exc:
        raise _http_error(exc) from None
    return InterchangePartOut.build(
        CatalogIndex.load(db), part, user.id, interchange.votes_by(db, user)
    )


@router.put("/{part_id}", responses={**_NOT_FOUND, **_READ_ONLY})
def replace_interchange_part(
    part_id: int, body: InterchangePartIn, user: CurrentUser, db: DbSession
) -> InterchangePartOut:
    idx = CatalogIndex.load(db)
    try:
        part = interchange.replace_part(
            db, user, idx, part_id,
            name=body.name, part_number=body.part_number or None,
            casting_numbers=body.casting_numbers or None, notes=body.notes or None,
            fitments=[f.to_input() for f in body.fitments], is_public=body.is_public,
        )  # fmt: skip
    except _ERRORS as exc:
        raise _http_error(exc) from None
    return InterchangePartOut.build(idx, part, user.id)


@router.delete(
    "/{part_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**_NOT_FOUND, **_READ_ONLY, **_IN_USE},
)
def delete_interchange_part(part_id: int, user: CurrentUser, db: DbSession) -> None:
    try:
        interchange.delete_part(db, user, part_id)
    except _ERRORS as exc:
        raise _http_error(exc) from None


@router.put("/{part_id}/fitments/{fitment_id}/vote", responses={**_NOT_FOUND, **_READ_ONLY})
def vote_on_fitment(
    part_id: int, fitment_id: int, body: VoteIn, user: CurrentUser, db: DbSession
) -> InterchangePartOut:
    """Confirm or dispute a fitment that another user shared."""
    try:
        part = interchange.vote(db, user, part_id, fitment_id, body.fits)
    except _ERRORS as exc:
        raise _http_error(exc) from None
    return InterchangePartOut.build(
        CatalogIndex.load(db), part, user.id, interchange.votes_by(db, user)
    )
