from geoalchemy2 import WKBElement, WKTElement
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.geo import GeoPoint


class ZipCode(Base):
    """US ZIP Code Tabulation Area centroids (Census Gazetteer, public domain)."""

    __tablename__ = "zip_codes"

    zip: Mapped[str] = mapped_column(String(5), primary_key=True)
    location: Mapped[WKBElement | WKTElement] = mapped_column(GeoPoint(), nullable=False)
