from typing import Self

from pydantic import BaseModel

from app.db.geo import meters_to_miles
from app.models.notification import NotificationMatch
from app.schemas.yard import YardVehicleOut
from app.services.matches import MatchWithDistance, YardMatchCount


class MatchedPart(BaseModel):
    id: int
    name: str
    #: The part asks for a body style or engine that the yard's listing doesn't mention.
    unconfirmed: bool

    @classmethod
    def from_model(cls, m: NotificationMatch) -> Self:
        return cls(id=m.wanted_part.id, name=m.wanted_part.name, unconfirmed=m.unconfirmed)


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
    vehicle: YardVehicleOut
    yard: MatchYard
    parts: list[MatchedPart]

    @classmethod
    def from_match(cls, m: MatchWithDistance) -> Self:
        n, yard = m.notification, m.notification.yard_vehicle.yard
        return cls(
            id=n.id,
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


class YardMatches(BaseModel):
    yard_id: int
    count: int


class MatchSummary(BaseModel):
    """Cars in yards now that suit the user's active parts."""

    total: int
    by_yard: list[YardMatches]

    @classmethod
    def from_counts(cls, counts: list[YardMatchCount]) -> Self:
        return cls(
            total=sum(c.count for c in counts),
            by_yard=[YardMatches(yard_id=c.yard_id, count=c.count) for c in counts],
        )
