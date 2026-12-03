from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.user import LocationUpdate, UserResponse, UserUpdate
from app.services import users as user_service

router = APIRouter(prefix="/me", tags=["me"])


@router.get("")
def get_me(user: CurrentUser) -> UserResponse:
    return UserResponse.from_model(user)


@router.patch("")
def update_me(body: UserUpdate, user: CurrentUser, db: DbSession) -> UserResponse:
    user_service.update_profile(
        db,
        user,
        display_name=body.display_name,
        email_alerts_enabled=body.email_alerts_enabled,
        fields_set=body.model_fields_set,
    )
    return UserResponse.from_model(user)


@router.put("/location")
def set_my_location(body: LocationUpdate, user: CurrentUser, db: DbSession) -> UserResponse:
    try:
        user_service.set_location(
            db, user, radius_miles=body.radius_miles, zip_code=body.zip, lat=body.lat, lng=body.lng
        )
    except user_service.UnknownZipError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown ZIP code: {body.zip}"
        ) from None
    return UserResponse.from_model(user)
