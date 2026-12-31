"""Alert emails: content, grouping, and never sending the same one twice."""

import contextlib
import smtplib
from email.message import EmailMessage
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.models.user import User
from app.models.yard import YardVehicle
from app.services.alerts import send_pending
from app.services.mailer import (
    MailOutcomeUnknownError,
    MailRejectedError,
    MailServerUnavailableError,
    SmtpMailer,
)
from app.services.matching import match_pending
from app.services.users import set_location
from app.sources.base import SourceVehicle
from tests.conftest import UserFactory, YardFactory
from tests.test_matching import COS, World, car


class Outbox:
    """Records messages; raises queued errors first."""

    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.sent: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> None:
        if self.errors:
            raise self.errors.pop(0)
        self.sent.append(message)


@pytest.fixture
def world(db: Session, make_yard: YardFactory) -> World:
    return World(db, make_yard(name="Tumbleweed Auto"))


@pytest.fixture
def user(db: Session, make_user: UserFactory) -> User:
    return set_location(db, make_user("a@example.com"), radius_miles=50, lat=COS[0], lng=COS[1])


def text_of(message: EmailMessage) -> str:
    return str(message.get_content())


def test_one_car_email(db: Session, world: World, user: User) -> None:
    world.want(user, world.chevelle(body_style_id=world.body("2DR-HT")))
    world.arrive(
        SourceVehicle(external_id="T-9", year=1970, make="CHEVY", model="CHEVELLE",
                      color="RED", row="12", stall="4")
    )  # fmt: skip
    match_pending(db)
    outbox = Outbox()
    result = send_pending(db, outbox)

    assert (result.emails, result.notifications, result.failed) == (1, 1, 0)
    (message,) = outbox.sent
    assert message["To"] == "a@example.com"
    assert message["Subject"] == "1970 Chevrolet Chevelle at Tumbleweed Auto"
    body = text_of(message)
    assert "1970 Chevrolet Chevelle, red" in body
    assert "Tumbleweed Auto, Colorado Springs, CO (15 miles)" in body
    assert "row 12, stall 4, stock number T-9" in body
    assert "For: Part (body style or engine not confirmed)" in body


def test_everything_waiting_goes_in_one_email_once(db: Session, world: World, user: User) -> None:
    world.arrive(car("A"), car("B"), car("C"))
    world.want(user, world.chevelle())
    outbox = Outbox()
    assert send_pending(db, outbox).notifications == 3
    assert send_pending(db, outbox).emails == 0
    assert [m["Subject"] for m in outbox.sent] == ["3 cars match your wanted list"]


def test_every_car_is_described_however_many(db: Session, world: World, user: User) -> None:
    world.arrive(*(car(f"S{i:03}", 1968 + i % 5) for i in range(120)))
    world.want(user, world.chevelle())
    outbox = Outbox()
    assert send_pending(db, outbox).notifications == 120
    lines = text_of(outbox.sent[0]).splitlines()
    for i in range(120):
        at = lines.index(f"  stock number S{i:03}")
        assert lines[at - 2] == f"{1968 + i % 5} Chevrolet Chevelle"
        assert lines[at - 1].startswith("  Tumbleweed Auto, ")
        assert lines[at + 1] == "  For: Part"


def test_each_user_gets_only_their_own(
    db: Session, world: World, user: User, make_user: UserFactory
) -> None:
    other = set_location(db, make_user("b@example.com"), radius_miles=50, lat=COS[0], lng=COS[1])
    world.want(user, world.chevelle(1970, 1970))
    world.want(other, world.chevelle(1971, 1971))
    world.arrive(car("A", 1970), car("B", 1971))
    match_pending(db)
    outbox = Outbox()
    send_pending(db, outbox)
    assert {m["To"]: m["Subject"][:4] for m in outbox.sent} == {
        "a@example.com": "1970", "b@example.com": "1971",
    }  # fmt: skip


def test_nothing_is_sent_when_no_longer_relevant(db: Session, world: World, user: User) -> None:
    part = world.want(user, world.chevelle())
    world.arrive(car())
    match_pending(db)
    outbox = Outbox()

    user.email_alerts_enabled = False
    db.commit()
    assert send_pending(db, outbox).emails == 0
    user.email_alerts_enabled = True
    db.commit()

    world.edit(user, part, is_active=False)
    assert send_pending(db, outbox).emails == 0
    world.edit(user, part, is_active=True)

    db.execute(update(YardVehicle).values(removed_at=world.clock))
    assert send_pending(db, outbox).emails == 0
    db.execute(update(YardVehicle).values(removed_at=None))
    assert send_pending(db, outbox).emails == 1


def test_yard_text_cannot_break_the_headers(db: Session, world: World, user: User) -> None:
    world.want(user, world.make("Chevrolet", 1960, 1980))
    world.arrive(car("A", 1970, "CHEVY", "ODD\r\nBcc: someone@example.com"))
    match_pending(db)
    outbox = Outbox()
    send_pending(db, outbox)
    (message,) = outbox.sent
    assert message["Bcc"] is None
    assert message["Subject"].startswith("1970 Chevrolet ODD Bcc:")


# --- failures ---------------------------------------------------------------------------


def _one_waiting(db: Session, world: World, user: User) -> None:
    world.want(user, world.chevelle())
    world.arrive(car())
    match_pending(db)


def test_an_outage_is_retried(db: Session, world: World, user: User) -> None:
    _one_waiting(db, world, user)
    outbox = Outbox(*[MailServerUnavailableError("down")] * 10)
    for _ in range(10):  # well past the limit for refusals
        assert send_pending(db, outbox).failed == 1
    assert send_pending(db, outbox).emails == 1


def test_refusals_are_retried_only_so_often(db: Session, world: World, user: User) -> None:
    _one_waiting(db, world, user)
    outbox = Outbox(*[MailRejectedError("no such mailbox")] * 5)
    for _ in range(5):
        assert send_pending(db, outbox).failed == 1
    result = send_pending(db, outbox)
    assert (result.failed, result.emails) == (0, 0)


def test_a_refusal_does_not_hold_up_other_users(
    db: Session, world: World, user: User, make_user: UserFactory
) -> None:
    other = set_location(db, make_user("b@example.com"), radius_miles=50, lat=COS[0], lng=COS[1])
    world.want(other, world.chevelle())
    _one_waiting(db, world, user)
    outbox = Outbox(MailRejectedError("no such mailbox"))
    result = send_pending(db, outbox)
    assert (result.failed, result.emails) == (1, 1)


@pytest.mark.parametrize("error", [MailOutcomeUnknownError("dropped"), KeyboardInterrupt()])
def test_an_email_that_may_have_gone_out_is_not_sent_again(
    db: Session, world: World, user: User, error: Any
) -> None:
    """Covers both a dropped connection and the worker dying mid-send."""
    _one_waiting(db, world, user)
    with contextlib.suppress(KeyboardInterrupt):
        send_pending(db, Outbox(error))
    outbox = Outbox()
    assert send_pending(db, outbox).emails == 0
    row = db.scalars(select(Notification).execution_options(populate_existing=True)).one()
    assert row.email_claimed_at is not None and row.emailed_at is None


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (smtplib.SMTPRecipientsRefused({}), MailRejectedError),
        (smtplib.SMTPDataError(554, b"spam"), MailRejectedError),
        (smtplib.SMTPServerDisconnected("gone"), MailOutcomeUnknownError),
        (TimeoutError(), MailOutcomeUnknownError),
    ],
)
def test_smtp_errors_are_classified(raised: Exception, expected: type[Exception]) -> None:
    connection = MagicMock()
    connection.send_message.side_effect = raised
    with (
        patch("app.services.mailer.smtplib.SMTP", return_value=connection),
        pytest.raises(expected),
    ):
        SmtpMailer().send(EmailMessage())
    connection.close.assert_called_once_with()


def test_failing_to_connect_means_unavailable() -> None:
    with (
        patch("app.services.mailer.smtplib.SMTP", side_effect=ConnectionRefusedError()),
        pytest.raises(MailServerUnavailableError),
    ):
        SmtpMailer().send(EmailMessage())


# --- cars that cover several parts ----------------------------------------------------------


def test_a_car_with_several_parts_says_so_in_the_subject(
    db: Session, world: World, user: User
) -> None:
    world.want(user, world.chevelle())
    world.want(user, world.platform("GM-A", 1968, 1972))
    paused = world.want(user, world.chevelle())
    world.arrive(car())
    match_pending(db)
    world.edit(user, paused, is_active=False)
    outbox = Outbox()
    send_pending(db, outbox)
    (message,) = outbox.sent
    assert message["Subject"] == "2 of your parts: 1970 Chevrolet Chevelle at Tumbleweed Auto"
    assert "Could supply 2 of your parts:" in text_of(message)


def test_cars_with_the_most_parts_lead_the_email(db: Session, world: World, user: User) -> None:
    world.want(user, world.chevelle(1968, 1972))
    world.want(user, world.chevelle(1971, 1971))
    world.arrive(car("BOTH", 1971))
    world.arrive(car("BOTH", 1971), car("NEWER", 1970))
    match_pending(db)
    outbox = Outbox()
    send_pending(db, outbox)
    body = text_of(outbox.sent[0])
    assert "1 of them could supply more than one part on your list." in body
    assert body.index("BOTH") < body.index("NEWER")
