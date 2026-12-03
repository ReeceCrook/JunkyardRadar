from datetime import datetime

from geoalchemy2 import WKBElement, WKTElement
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.geo import GeoPoint, miles_to_meters
from app.db.mixins import TimestampMixin

DEFAULT_RADIUS_M = miles_to_meters(100)
MAX_RADIUS_M = miles_to_meters(500)


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # CITEXT: the unique index is case-insensitive, so Bob@x.com can't register twice as bob@x.com.
    email: Mapped[str] = mapped_column(CITEXT, unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(80))

    home_zip: Mapped[str | None] = mapped_column(String(5))
    home_location: Mapped[WKBElement | WKTElement | None] = mapped_column(GeoPoint())
    search_radius_m: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=str(DEFAULT_RADIUS_M)
    )
    email_alerts_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )

    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint(
            f"search_radius_m > 0 AND search_radius_m <= {MAX_RADIUS_M}", name="radius_range"
        ),
        # GiST index: lets PostGIS answer "which users are within X of this yard" (M5)
        # without scanning every row.
        Index("ix_users_home_location", "home_location", postgresql_using="gist"),
    )


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="refresh_tokens")
