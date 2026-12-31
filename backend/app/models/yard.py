from datetime import date, datetime
from typing import Any

from geoalchemy2 import WKBElement, WKTElement
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.geo import GeoPoint
from app.db.mixins import TimestampMixin
from app.models.catalog import BodyStyle, Make, Model


class Yard(TimestampMixin, Base):
    __tablename__ = "yards"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    address: Mapped[str] = mapped_column(String(200), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(2), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(10), nullable=False)
    location: Mapped[WKBElement | WKTElement] = mapped_column(GeoPoint(), nullable=False)

    # Which adapter fetches this yard's inventory, and its per-yard settings.
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    last_ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # The main geo index: "yards within N miles of this user" (and of each user, in M5).
        Index("ix_yards_location", "location", postgresql_using="gist"),
    )


class YardVehicle(Base):
    """One car sitting in one yard. Rows are never deleted: `removed_at` marks departure.

    - `first_seen_at` / `last_seen_at` / `removed_at` are what *we* observed.
    - `last_seen_run_id` is the ingestion run that last saw the car. Departures are "active
      but not seen by this run", which (unlike comparing timestamps) can't be fooled by
      clock differences between containers.
    - `superseded_at` is set when the yard reuses this stock number for a different car:
      this row is retired and a new row takes over the stock number.
    - `arrived_on` is what the yard claims (often the "date set" in the yard).
    - `raw_*` keep the source's original text even after resolving to catalog IDs.
    """

    __tablename__ = "yard_vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    yard_id: Mapped[int] = mapped_column(ForeignKey("yards.id", ondelete="CASCADE"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(80), nullable=False)  # yard's stock number

    year: Mapped[int] = mapped_column(Integer, nullable=False)
    make_id: Mapped[int | None] = mapped_column(ForeignKey("makes.id"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id"))
    body_style_id: Mapped[int | None] = mapped_column(ForeignKey("body_styles.id"))
    raw_make: Mapped[str] = mapped_column(String(80), nullable=False)
    raw_model: Mapped[str] = mapped_column(String(120), nullable=False)
    raw_body: Mapped[str | None] = mapped_column(String(80))
    raw_engine: Mapped[str | None] = mapped_column(String(80))

    vin: Mapped[str | None] = mapped_column(String(17))  # pre-1981 VINs are shorter
    color: Mapped[str | None] = mapped_column(String(40))
    row_label: Mapped[str | None] = mapped_column(String(20))
    stall: Mapped[str | None] = mapped_column(String(20))
    photo_url: Mapped[str | None] = mapped_column(Text)
    arrived_on: Mapped[date | None] = mapped_column()

    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="SET NULL")
    )

    # NULL = not yet compared with wanted lists. This marker, not the ingestion result, is
    # what drives matching, so a crash after ingestion commits can't lose alerts.
    matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    yard: Mapped[Yard] = relationship()
    make: Mapped[Make | None] = relationship()
    model: Mapped[Model | None] = relationship()
    body_style: Mapped[BodyStyle | None] = relationship()

    __table_args__ = (
        # Idempotent ingestion: re-reading the same feed upserts instead of duplicating.
        # Partial, so a superseded row (stock number reused for another car) steps aside.
        Index(
            "uq_yard_vehicles_current_stock",
            "yard_id",
            "external_id",
            unique=True,
            postgresql_where="superseded_at IS NULL",
        ),
        # Partial indexes: matching and browsing only care about cars still in the yard.
        Index(
            "ix_yard_vehicles_active_make_model_year",
            "make_id",
            "model_id",
            "year",
            postgresql_where="removed_at IS NULL",
        ),
        Index("ix_yard_vehicles_active_yard", "yard_id", postgresql_where="removed_at IS NULL"),
        Index("ix_yard_vehicles_vin", "vin"),
        Index(
            "ix_yard_vehicles_unmatched",
            "id",
            postgresql_where="matched_at IS NULL AND removed_at IS NULL",
        ),
    )


class IngestionRun(Base):
    """Audit row for every ingestion attempt: what happened, and why it failed."""

    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    yard_id: Mapped[int] = mapped_column(ForeignKey("yards.id", ondelete="CASCADE"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # succeeded|failed|skipped
    seen_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    removed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unresolved_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (Index("ix_ingestion_runs_yard_started", "yard_id", "started_at"),)
