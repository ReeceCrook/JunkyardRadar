"""Interchange: which vehicles carry the same physical part.

    InterchangePart ──< PartFitment >── Make / Model
    "Rear axle, 3507686"   1973–1974 Dodge W100, per the factory parts book, p. 3-12

A wanted part can link to an interchange part, and then every fitment is searched as well as
the vehicles its owner listed. A wrong fitment sends someone to a yard for a part that
doesn't fit, so each one must say where it came from, and that source decides how sure we
claim to be (see services.interchange.CONFIDENCE).

`owner_id` NULL is the shared library, loaded from data/interchange.yaml. Otherwise a user
entered the part, and it's private to them unless they set `is_public`. Other users can then
confirm or dispute each fitment (FitmentVote).

Fitments are never edited or deleted: a change retires the old rows and adds new ones, so a
past match keeps the reason it was given, and votes never carry over to a changed claim.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin
from app.models.catalog import BodyStyle, Make, Model


def _keys_of(column: str) -> str:
    """SQL for the normalized numbers in a text column: "3507-883 / 3507884" →
    {3507883, 3507884}. Must agree with services.part_numbers, which does it for searches."""
    # Upper-cased last: before that, some accented letters would turn into plain ones.
    split = f"translate({column}, ',;&', '///')"
    return f"string_to_array(upper(regexp_replace({split}, '[^A-Za-z0-9/]', '', 'g')), '/')"


class InterchangePart(TimestampMixin, Base):
    __tablename__ = "interchange_parts"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # The YAML's natural key. Only shared parts have one.
    slug: Mapped[str | None] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # One number, or several separated by "/", "," or ";" (the library's pairs are right / left).
    part_number: Mapped[str | None] = mapped_column(String(60))
    # Numbers cast or stamped into the metal. Often not the parts-book number, and one casting
    # can be finished into several different parts, so a hit on one is a weaker clue.
    casting_numbers: Mapped[str | None] = mapped_column(String(200))
    # Kept by Postgres, so nothing that writes the numbers can forget them.
    part_number_keys: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text), Computed(_keys_of("part_number"), persisted=True)
    )
    casting_number_keys: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text), Computed(_keys_of("casting_numbers"), persisted=True)
    )
    notes: Mapped[str | None] = mapped_column(Text)
    # Made up to show how the feature works. Labelled wherever it appears.
    is_sample: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    # The owner chose to let everyone see and use it.
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    fitments: Mapped[list["PartFitment"]] = relationship(
        back_populates="interchange_part",
        primaryjoin="and_(PartFitment.interchange_part_id == InterchangePart.id,"
        " PartFitment.retired_at.is_(None))",
        order_by="PartFitment.id",
        viewonly=True,
    )

    __table_args__ = (
        CheckConstraint("(owner_id IS NULL) = (slug IS NOT NULL)", name="shared_has_slug"),
        CheckConstraint("owner_id IS NULL OR NOT is_sample", name="samples_are_shared"),
        CheckConstraint("owner_id IS NOT NULL OR NOT is_public", name="public_has_owner"),
        Index("ix_interchange_parts_number_keys", "part_number_keys", postgresql_using="gin"),
        Index("ix_interchange_parts_casting_keys", "casting_number_keys", postgresql_using="gin"),
    )


class PartFitment(Base):
    """One model and year range that carries the part, and who says so."""

    __tablename__ = "part_fitments"

    id: Mapped[int] = mapped_column(primary_key=True)
    interchange_part_id: Mapped[int] = mapped_column(
        ForeignKey("interchange_parts.id", ondelete="CASCADE"), nullable=False
    )
    make_id: Mapped[int] = mapped_column(ForeignKey("makes.id"), nullable=False)
    # Required, unlike in a wanted-part criterion: "any Dodge" is never a fitment.
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), nullable=False)
    year_start: Mapped[int] = mapped_column(Integer, nullable=False)
    year_end: Mapped[int] = mapped_column(Integer, nullable=False)
    body_style_id: Mapped[int | None] = mapped_column(ForeignKey("body_styles.id"))

    source_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    source: Mapped[str] = mapped_column(String(300), nullable=False)  # "1978–81 book, p. 3-12"
    source_url: Mapped[str | None] = mapped_column(String(500))
    # What year, make and model can't settle: gear ratio, lug count, 2WD or 4WD, engine.
    # Yard listings don't say, so it's shown to the user rather than matched on.
    check_note: Mapped[str | None] = mapped_column(String(300))
    # Totals of FitmentVote, kept so matching doesn't have to count.
    confirm_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    dispute_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    interchange_part: Mapped[InterchangePart] = relationship(back_populates="fitments")
    make: Mapped[Make] = relationship()
    model: Mapped[Model] = relationship()
    body_style: Mapped[BodyStyle | None] = relationship()

    __table_args__ = (
        CheckConstraint("year_start <= year_end", name="year_order"),
        CheckConstraint(
            "source_kind IN ('factory_book', 'first_hand', 'secondhand')", name="source_kind"
        ),
        CheckConstraint("btrim(source) <> ''", name="source_given"),
        Index(
            "ix_part_fitments_current_part",
            "interchange_part_id",
            postgresql_where="retired_at IS NULL",
        ),
        Index("ix_part_fitments_model", "model_id", postgresql_where="retired_at IS NULL"),
    )


class FitmentVote(Base):
    """Another user's word that a shared fitment is right or wrong. One each."""

    __tablename__ = "fitment_votes"

    fitment_id: Mapped[int] = mapped_column(
        ForeignKey("part_fitments.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    fits: Mapped[bool] = mapped_column(Boolean, nullable=False)
