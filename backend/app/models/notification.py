"""Alerts: "this car, in this yard, has something you want".

    Notification (user, yard vehicle) ──< NotificationMatch >── WantedPart

One row per user and car, however many of the user's parts it could supply. The unique
constraint is what guarantees nobody is alerted twice about the same car.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.interchange import PartFitment
from app.models.user import User
from app.models.wanted import WantedPart
from app.models.yard import YardVehicle


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    yard_vehicle_id: Mapped[int] = mapped_column(
        ForeignKey("yard_vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # When the user first had this car on screen in their matches. NULL = new to them.
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Claimed (and committed) just before sending, `emailed_at` set just after. Claimed but
    # never emailed means we can't tell whether it went out, so it isn't sent again.
    email_claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Times the mail server refused this email (outages don't count).
    email_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    user: Mapped[User] = relationship()
    yard_vehicle: Mapped[YardVehicle] = relationship()
    matches: Mapped[list["NotificationMatch"]] = relationship(
        back_populates="notification", passive_deletes=True
    )

    __table_args__ = (
        UniqueConstraint("user_id", "yard_vehicle_id"),
        Index("ix_notifications_unsent", "user_id", postgresql_where="email_claimed_at IS NULL"),
        Index("ix_notifications_unseen", "user_id", postgresql_where="seen_at IS NULL"),
    )


class NotificationMatch(Base):
    """Which wanted part the car matched, and how sure we are."""

    __tablename__ = "notification_matches"

    notification_id: Mapped[int] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True
    )
    wanted_part_id: Mapped[int] = mapped_column(
        ForeignKey("wanted_parts.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # The part asks for a body style or engine that the yard's listing doesn't tell us.
    unconfirmed: Mapped[bool] = mapped_column(Boolean, nullable=False)

    # Why it matched: the user listed this vehicle themselves, an interchange fitment says it
    # carries the same part, or both.
    listed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    fitment_id: Mapped[int | None] = mapped_column(
        ForeignKey("part_fitments.id", ondelete="CASCADE"), index=True
    )

    notification: Mapped[Notification] = relationship(back_populates="matches")
    wanted_part: Mapped[WantedPart] = relationship()
    fitment: Mapped[PartFitment | None] = relationship()

    __table_args__ = (CheckConstraint("listed OR fitment_id IS NOT NULL", name="has_reason"),)
