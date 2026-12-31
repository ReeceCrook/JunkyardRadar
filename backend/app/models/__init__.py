"""Import every model module here so `Base.metadata` is complete for Alembic autogenerate."""

from app.db.base import Base
from app.models.catalog import (
    BodyStyle,
    Engine,
    Make,
    MakeAlias,
    Model,
    ModelAlias,
    ModelGeneration,
    Platform,
)
from app.models.user import RefreshToken, User
from app.models.wanted import WantedPart, WantedPartCriterion
from app.models.yard import IngestionRun, Yard, YardVehicle
from app.models.zip_code import ZipCode

__all__ = [
    "Base",
    "BodyStyle",
    "Engine",
    "IngestionRun",
    "Make",
    "MakeAlias",
    "Model",
    "ModelAlias",
    "ModelGeneration",
    "Platform",
    "RefreshToken",
    "User",
    "WantedPart",
    "WantedPartCriterion",
    "Yard",
    "YardVehicle",
    "ZipCode",
]
