"""Email users about notifications that haven't been emailed.

Everything waiting for a user goes in one email, so a broad new wanted part that matches
forty cars sends one message rather than forty. Every car is described in full, however many
there are.

Email can't take part in a database transaction, so a crash around the moment of sending
leaves a choice between maybe sending twice and maybe not sending. Users must never be
alerted twice, so each notification is claimed, and the claim committed, before sending.
The claim is released if the email definitely didn't go out, and otherwise kept.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from email.message import EmailMessage

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import get_settings
from app.db.geo import meters_to_miles
from app.models.interchange import PartFitment
from app.models.notification import Notification, NotificationMatch
from app.models.user import User
from app.models.wanted import WantedPart
from app.models.yard import Yard, YardVehicle
from app.services import interchange
from app.services.mailer import (
    Mailer,
    MailOutcomeUnknownError,
    MailRejectedError,
    MailServerUnavailableError,
    SmtpMailer,
)

logger = logging.getLogger(__name__)


@dataclass
class SendResult:
    emails: int = 0
    notifications: int = 0
    failed: int = 0


def _sendable() -> list[ColumnElement[bool]]:
    """Unsent, and still worth sending: the car is there and the part is still wanted."""
    return [
        Notification.email_claimed_at.is_(None),
        Notification.email_attempts < get_settings().email_max_attempts,
        Notification.user.has(User.email_alerts_enabled),
        Notification.yard_vehicle.has(
            YardVehicle.removed_at.is_(None) & YardVehicle.yard.has(Yard.is_active)
        ),
        Notification.matches.any(NotificationMatch.wanted_part.has(WantedPart.is_active)),
    ]


def send_pending(db: Session, mailer: Mailer | None = None) -> SendResult:
    """Send one email to each user with something waiting. Commits per user."""
    mailer = mailer or SmtpMailer()
    result = SendResult()
    user_ids = db.scalars(select(Notification.user_id).where(*_sendable()).distinct()).all()
    db.rollback()
    for user_id in user_ids:
        ids = db.scalars(
            select(Notification.id)
            .where(Notification.user_id == user_id, *_sendable())
            .with_for_update(of=Notification, skip_locked=True)
        ).all()
        if not ids:  # another worker got here first
            db.rollback()
            continue
        message = _compose(db, user_id, ids)
        _update(db, ids, email_claimed_at=func.now())
        db.commit()

        try:
            mailer.send(message)
        except MailServerUnavailableError as exc:
            _update(db, ids, email_claimed_at=None)
            db.commit()
            logger.warning("mail server unavailable, will retry: %s", exc)
            result.failed += 1
            break  # it'll be the same for everyone else
        except MailRejectedError as exc:
            _update(db, ids, email_claimed_at=None, email_attempts=Notification.email_attempts + 1)
            db.commit()
            logger.warning("alert email for user %s rejected: %s", user_id, exc)
            result.failed += 1
        except MailOutcomeUnknownError as exc:
            logger.error("alert email for user %s may not have been sent: %s", user_id, exc)
            result.failed += 1
        else:
            _update(db, ids, emailed_at=func.now())
            db.commit()
            result.emails += 1
            result.notifications += len(ids)
    return result


def _update(db: Session, ids: Sequence[int], **values: object) -> None:
    db.execute(
        update(Notification)
        .where(Notification.id.in_(ids))
        .values(**values)
        .execution_options(synchronize_session=False)
    )


# --- the message ---------------------------------------------------------------------


def _compose(db: Session, user_id: int, ids: Sequence[int]) -> EmailMessage:
    user = db.get_one(User, user_id)
    rows = db.execute(
        select(Notification, func.ST_Distance(Yard.location, User.home_location))
        .join(Notification.yard_vehicle)
        .join(YardVehicle.yard)
        .join(User, User.id == Notification.user_id)
        .where(Notification.id.in_(ids))
        .options(
            joinedload(Notification.yard_vehicle).options(
                joinedload(YardVehicle.yard),
                joinedload(YardVehicle.make),
                joinedload(YardVehicle.model),
            ),
            selectinload(Notification.matches).options(
                joinedload(NotificationMatch.wanted_part),
                joinedload(NotificationMatch.fitment).joinedload(PartFitment.interchange_part),
            ),
        )
        .order_by(YardVehicle.first_seen_at.desc(), Notification.id.desc())
        .execution_options(populate_existing=True)
    ).all()

    # The trips most worth making first. The sort is stable, so otherwise newest first.
    rows = sorted(rows, key=lambda row: -len(_wanted(row[0])))
    several = sum(len(_wanted(n)) > 1 for n, _ in rows)
    settings = get_settings()
    lines = ["A car on your radar has turned up." if len(ids) == 1 else
             f"{len(ids)} cars on your radar have turned up."]  # fmt: skip
    if len(ids) > 1 and several:
        lines += ["", f"{several} of them could supply more than one part on your list."]
    for notification, distance_m in rows:
        lines += ["", *_describe(notification, distance_m)]
    lines += [
        "",
        "Cars can go quickly, so call the yard before you drive out.",
        "",
        f"See all your matches: {settings.frontend_url}/matches",
        f"Your wanted list: {settings.frontend_url}/wanted",
        f"Turn these emails off: {settings.frontend_url}/settings",
    ]

    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = user.email
    if len(ids) == 1:
        vehicle = rows[0][0].yard_vehicle
        subject = f"{_car_name(vehicle)} at {vehicle.yard.name}"
        if several:
            subject = f"{len(_wanted(rows[0][0]))} of your parts: {subject}"
        message["Subject"] = _one_line(subject)
    else:
        message["Subject"] = f"{len(ids)} cars match your wanted list"
    message.set_content("\n".join(lines))
    return message


def _wanted(notification: Notification) -> list[NotificationMatch]:
    """The parts it could supply that the user still wants."""
    matches = (m for m in notification.matches if m.wanted_part.is_active)
    return sorted(matches, key=lambda m: m.wanted_part_id)


def _describe(notification: Notification, distance_m: float | None) -> list[str]:
    vehicle, yard = notification.yard_vehicle, notification.yard_vehicle.yard
    name = _car_name(vehicle)
    lines = [f"{name}, {vehicle.color.lower()}" if vehicle.color else name]
    where = f"  {yard.name}, {yard.city}, {yard.state}"
    if distance_m is not None:
        where += f" ({meters_to_miles(distance_m):.0f} miles)"
    lines.append(where)
    spot = [f"stock number {vehicle.external_id}"]
    if vehicle.stall:
        spot.insert(0, f"stall {vehicle.stall}")
    if vehicle.row_label:
        spot.insert(0, f"row {vehicle.row_label}")
    lines.append("  " + ", ".join(spot))
    matches = _wanted(notification)
    if len(matches) > 1:
        lines.append(f"  Could supply {len(matches)} of your parts:")
    for match in matches:
        note = " (body style or engine not confirmed)" if match.unconfirmed else ""
        lines.append(f"  For: {match.wanted_part.name}{note}")
        if match.fitment is not None:
            lines += _why(match.fitment, notification.user_id, listed=match.listed)
    return [_one_line(line, keep_indent=True) for line in lines]


_HOW_SURE = {
    "high": "from the factory parts book",
    "medium": "from someone who has swapped or compared it",
    "low": "reported, not confirmed",
    "confirmed": "shared by a user and confirmed by others",
    "disputed": "DISPUTED: other users say it doesn't fit",
    "sample": "SAMPLE DATA, not a real fitment",
}


def _why(fitment: PartFitment, viewer_id: int, *, listed: bool) -> list[str]:
    """Where the claim that this car carries the part comes from, and what could be wrong."""
    part = fitment.interchange_part
    sure = _HOW_SURE[interchange.confidence(part, fitment, viewer_id)]
    lead = "Also in the part library" if listed else "Not a car you listed. Same part"
    lines = [f"    {lead}: {part.name} ({sure}). Source: {fitment.source}"]
    if fitment.check_note:
        lines.append(f"    Check on the car: {fitment.check_note}")
    elif not listed:
        lines.append("    Compare it with yours before you pay: options can differ.")
    return lines


def _car_name(v: YardVehicle) -> str:
    make = v.make.name if v.make else v.raw_make
    model = v.model.name if v.model else v.raw_model
    return f"{v.year} {make} {model}"


def _one_line(text: str, *, keep_indent: bool = False) -> str:
    """Yard text is untrusted; a stray newline would break the layout or the headers."""
    indent = text[: len(text) - len(text.lstrip(" "))] if keep_indent else ""
    return indent + " ".join(text.split())
