"""Import every model module here so `Base.metadata` is complete for Alembic autogenerate."""

from app.db.base import Base
from app.models.user import RefreshToken, User
from app.models.zip_code import ZipCode

__all__ = ["Base", "RefreshToken", "User", "ZipCode"]
