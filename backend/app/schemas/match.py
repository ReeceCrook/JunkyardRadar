from typing import Self

from pydantic import BaseModel, Field

from app.db.geo import meters_to_miles
from app.models.interchange import PartFitment
from app.models.notification import NotificationMatch
from app.schemas.yard import YardVehicleOut
from app.services import interchange
from app.services.matches import MatchWithDistance, YardMatchCount


class MatchFit(BaseModel):
    """The interchange fitment that says this car carries the part."""

    part_name: str
    confidence: interchange.Confidence
    source: str
    source_url: str | None
    #: What year, make and model can't settle, e.g. the gear ratio.
    check_note: str | None

    @classmethod
    def from_model(cls, f: PartFitment, viewer_id: int) -> Self:
        return cls(
            part_name=f.interchange_part.name,
            confidence=interchange.confidence(f.interchange_part, f, viewer_id),
            source=f.source,
            source_url=interchange.link_for(f.interchange_part, f, viewer_id),
            check_note=f.check_note,
        )


class MatchedPart(BaseModel):
    id: int
    name: str
    #: The part asks for a body style or engine that the yard's listing doesn't mention.
    unconfirmed: bool
    #: The user named this vehicle themselves. If not, `fit` says why it's here.
    listed: bool
    fit: MatchFit | None

    @classmethod
    def from_model(cls, m: NotificationMatch) -> Self:
        return cls(
            id=m.wanted_part.id,
            name=m.wanted_part.name,
            unconfirmed=m.unconfirmed,
            listed=m.listed,
            fit=MatchFit.from_model(m.fitment, m.wanted_part.user_id) if m.fitment else None,
        )


class MatchYard(BaseModel):
    id: int
    slug: str
    name: str
    city: str
    state: str
    distance_miles: float | None


class MatchOut(BaseModel):
    """A car that suits one or more of the user's active wanted parts."""

    id: int
    is_new: bool = Field(description="Not yet marked as seen by the user")
    vehicle: YardVehicleOut
    yard: MatchYard
    parts: list[MatchedPart]

    @classmethod
    def from_match(cls, m: MatchWithDistance) -> Self:
        n, yard = m.notification, m.notification.yard_vehicle.yard
        return cls(
            id=n.id,
            is_new=n.seen_at is None,
            vehicle=YardVehicleOut.from_model(n.yard_vehicle),
            yard=MatchYard(
                id=yard.id,
                slug=yard.slug,
                name=yard.name,
                city=yard.city,
                state=yard.state,
                distance_miles=round(meters_to_miles(m.distance_m), 1)
                if m.distance_m is not None
                else None,
            ),
            parts=[
                MatchedPart.from_model(p)
                for p in sorted(n.matches, key=lambda p: p.wanted_part_id)
                if p.wanted_part.is_active
            ],
        )


class MatchPage(BaseModel):
    items: list[MatchOut]
    total: int
    limit: int
    offset: int


class SeenIn(BaseModel):
    ids: list[int] = Field(max_length=100, description="Matches the user has on screen")


class YardMatches(BaseModel):
    yard_id: int
    count: int


class MatchSummary(BaseModel):
    """Cars in yards now that suit the user's active parts."""

    total: int
    unseen: int
    several: int = Field(description="Cars that could supply more than one part")
    by_yard: list[YardMatches]

    @classmethod
    def from_counts(cls, counts: list[YardMatchCount]) -> Self:
        return cls(
            total=sum(c.count for c in counts),
            unseen=sum(c.unseen for c in counts),
            several=sum(c.several for c in counts),
            by_yard=[YardMatches(yard_id=c.yard_id, count=c.count) for c in counts],
        )
