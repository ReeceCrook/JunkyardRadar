"""A user's wanted list: parts, each with the donor vehicles it can come from.

    WantedPart ──< WantedPartCriterion
    "12-bolt rear end"   platform=GM-A, 1968–1972
                         make=Chevrolet, model=Chevelle, 1964–1967

A criterion targets either a platform (which spans makes: the GM A-body covers Chevelle,
GTO, Cutlass and Skylark) or a make with an optional model, always with a year range.
Body style and engine optionally narrow it. Everything is a catalog ID, never a string,
so criteria stay valid when catalog spellings change.

A part can also link to an interchange part, whose fitments (other vehicles carrying the same
part) are searched too. They're read from there when matching, not copied into criteria, so a
correction reaches everyone who links to it.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin
from app.models.catalog import BodyStyle, Engine, Make, Model, Platform
from app.models.interchange import InterchangePart


class WantedPart(TimestampMixin, Base):
    __tablename__ = "wanted_parts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    # Paused parts keep their criteria but don't alert (found one, or on hold).
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    # Parts are retired, not deleted, so this only fires if the part's owner is deleted.
    interchange_part_id: Mapped[int | None] = mapped_column(
        ForeignKey("interchange_parts.id", ondelete="SET NULL"), index=True
    )
    # NULL = needs matching against current inventory. Reset (always with a SQL UPDATE, see
    # services.matching) when the criteria, the interchange part or
    # its fitments, `is_active` or the owner's location change.
    matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    interchange_part: Mapped[InterchangePart | None] = relationship()
    criteria: Mapped[list["WantedPartCriterion"]] = relationship(
        back_populates="wanted_part",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="WantedPartCriterion.id",
    )

    __table_args__ = (
        Index("ix_wanted_parts_unmatched", "id", postgresql_where="matched_at IS NULL"),
    )


class WantedPartCriterion(Base):
    __tablename__ = "wanted_part_criteria"

    id: Mapped[int] = mapped_column(primary_key=True)
    wanted_part_id: Mapped[int] = mapped_column(
        ForeignKey("wanted_parts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    platform_id: Mapped[int | None] = mapped_column(ForeignKey("platforms.id"))
    make_id: Mapped[int | None] = mapped_column(ForeignKey("makes.id"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id"))
    year_start: Mapped[int] = mapped_column(Integer, nullable=False)
    year_end: Mapped[int] = mapped_column(Integer, nullable=False)
    body_style_id: Mapped[int | None] = mapped_column(ForeignKey("body_styles.id"))
    engine_id: Mapped[int | None] = mapped_column(ForeignKey("engines.id"))

    wanted_part: Mapped[WantedPart] = relationship(back_populates="criteria")
    platform: Mapped[Platform | None] = relationship()
    make: Mapped[Make | None] = relationship()
    model: Mapped[Model | None] = relationship()
    body_style: Mapped[BodyStyle | None] = relationship()
    engine: Mapped[Engine | None] = relationship()

    __table_args__ = (
        CheckConstraint("year_start <= year_end", name="year_order"),
        # Exactly one way of naming the vehicle: a platform, or a make (+ optional model).
        CheckConstraint(
            "(platform_id IS NOT NULL AND make_id IS NULL AND model_id IS NULL)"
            " OR (platform_id IS NULL AND make_id IS NOT NULL)",
            name="platform_xor_make",
        ),
        # Matching (M5) looks criteria up from a vehicle's make/model and from platforms.
        Index("ix_wanted_part_criteria_make_model", "make_id", "model_id"),
        Index("ix_wanted_part_criteria_platform", "platform_id"),
    )
