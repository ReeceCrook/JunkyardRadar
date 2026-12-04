"""Vehicle catalog: the normalized vocabulary for vehicles.

Everything that describes a vehicle (yard inventory, wanted-part criteria, and later
interchange data and cowl-tag decoding) points at these tables by ID, so spelling
lives in exactly one place: the seed data in `data/catalog.yaml`.

    Make ──< Model ──< ModelGeneration >── Platform
                         (year range)        (e.g. GM A-body)

A platform spans makes (the GM A-body covers Chevelle, GTO, Cutlass and Skylark), which
is why wanted-part criteria can target a platform instead of listing every model.
"""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Make(Base):
    __tablename__ = "makes"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    # Set when the make disappears from catalog.yaml. Kept (yard vehicles may reference it)
    # but excluded from name resolution.
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    models: Mapped[list["Model"]] = relationship(back_populates="make")


class Model(Base):
    __tablename__ = "models"

    id: Mapped[int] = mapped_column(primary_key=True)
    make_id: Mapped[int] = mapped_column(ForeignKey("makes.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # see Make

    make: Mapped[Make] = relationship(back_populates="models")
    generations: Mapped[list["ModelGeneration"]] = relationship(back_populates="model")

    __table_args__ = (UniqueConstraint("make_id", "slug"),)


class Platform(Base):
    __tablename__ = "platforms"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)  # "GM-A"
    name: Mapped[str] = mapped_column(String(80), nullable=False)  # "GM A-body"
    manufacturer_group: Mapped[str] = mapped_column(String(40), nullable=False)  # "GM"
    notes: Mapped[str | None] = mapped_column(Text)


class ModelGeneration(Base):
    """A model's production span, optionally on a platform.

    A model can have several: the Monte Carlo was A-body 1970–77 and G-body 1978–88.
    """

    __tablename__ = "model_generations"

    id: Mapped[int] = mapped_column(primary_key=True)
    model_id: Mapped[int] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"), nullable=False
    )
    platform_id: Mapped[int | None] = mapped_column(ForeignKey("platforms.id", ondelete="SET NULL"))
    year_start: Mapped[int] = mapped_column(Integer, nullable=False)
    year_end: Mapped[int | None] = mapped_column(Integer)  # NULL = still in production
    name: Mapped[str | None] = mapped_column(String(80))  # "Fox body", "Square body"
    notes: Mapped[str | None] = mapped_column(Text)

    model: Mapped[Model] = relationship(back_populates="generations")
    platform: Mapped[Platform | None] = relationship()

    __table_args__ = (
        CheckConstraint("year_end IS NULL OR year_start <= year_end", name="year_order"),
        Index("ix_model_generations_model_years", "model_id", "year_start", "year_end"),
        Index("ix_model_generations_platform_id", "platform_id"),
    )


class BodyStyle(Base):
    __tablename__ = "body_styles"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)  # "2DR-HT"
    name: Mapped[str] = mapped_column(String(60), nullable=False)  # "2-door hardtop"
    # Raw spellings yards use ("2DR HT", "HARDTOP"). Small, fixed list, so an array is
    # simpler than a separate alias table.
    aliases: Mapped[list[str]] = mapped_column(ARRAY(String(40)), nullable=False, default=list)


class Engine(Base):
    """Engine reference data.

    Not resolved from raw yard strings yet: "350" alone is ambiguous (Chevy, Olds, Buick and
    Pontiac all built 350s), so resolving needs the make. Raw engine text is kept on yard
    vehicles until a source actually reports engines.
    """

    __tablename__ = "engines"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)  # "CHEVY-SBC-350"
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    family: Mapped[str | None] = mapped_column(String(60))  # "Chevrolet small-block"
    displacement_cc: Mapped[int | None] = mapped_column(Integer)


class MakeAlias(Base):
    __tablename__ = "make_aliases"

    # Stored as a normalized key (see vehicle_resolver.normalize_key), e.g. "CHEVY".
    alias: Mapped[str] = mapped_column(String(60), primary_key=True)
    make_id: Mapped[int] = mapped_column(ForeignKey("makes.id", ondelete="CASCADE"), nullable=False)


class ModelAlias(Base):
    """Alternate model names, optionally limited to a year range.

    The year range handles names that moved between models: a yard listing "MALIBU" for
    a 1970 car means a Chevelle (Malibu was a Chevelle trim until 1978).
    """

    __tablename__ = "model_aliases"

    id: Mapped[int] = mapped_column(primary_key=True)
    make_id: Mapped[int] = mapped_column(ForeignKey("makes.id", ondelete="CASCADE"), nullable=False)
    alias: Mapped[str] = mapped_column(String(80), nullable=False)
    model_id: Mapped[int] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"), nullable=False
    )
    year_start: Mapped[int | None] = mapped_column(Integer)
    year_end: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (
        UniqueConstraint("make_id", "alias", "year_start", postgresql_nulls_not_distinct=True),
    )
