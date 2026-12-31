"""Sending email over SMTP. Knows nothing about what the messages say."""

import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.core.config import get_settings


class MailServerUnavailableError(Exception):
    """Nothing was sent and the message isn't at fault: retry later."""


class MailRejectedError(Exception):
    """The server refused this message or recipient. It was not sent."""


class MailOutcomeUnknownError(Exception):
    """The connection failed after sending began, so the message may have gone out."""


class Mailer(Protocol):
    def send(self, message: EmailMessage) -> None: ...


class SmtpMailer:
    def send(self, message: EmailMessage) -> None:
        s = get_settings()
        try:
            smtp = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds)
        except (OSError, smtplib.SMTPException) as exc:
            raise MailServerUnavailableError(str(exc)) from exc
        try:
            try:
                if s.smtp_starttls:
                    smtp.starttls()
                if s.smtp_username:
                    smtp.login(s.smtp_username, s.smtp_password)
            except (OSError, smtplib.SMTPException) as exc:
                raise MailServerUnavailableError(str(exc)) from exc
            try:
                smtp.send_message(message)
            except (
                smtplib.SMTPRecipientsRefused,
                smtplib.SMTPResponseException,  # includes sender refused and data errors
                smtplib.SMTPNotSupportedError,
            ) as exc:
                raise MailRejectedError(str(exc)) from exc
            except (OSError, smtplib.SMTPException) as exc:
                raise MailOutcomeUnknownError(str(exc)) from exc
        finally:
            # Not quit(): the outcome is already known, and an error here would hide it.
            smtp.close()
