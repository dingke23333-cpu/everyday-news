from __future__ import annotations

import smtplib
import ssl
import time
from email.message import EmailMessage

from ai_digest.config import RuntimeSettings


class MailError(RuntimeError):
    """Raised after SMTP delivery retries are exhausted."""


def build_message(
    *,
    subject: str,
    text_body: str,
    html_body: str,
    settings: RuntimeSettings,
) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.mail_from
    message["To"] = settings.mail_to
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")
    return message


def _send_once(message: EmailMessage, settings: RuntimeSettings) -> None:
    context = ssl.create_default_context()
    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            timeout=30,
            context=context,
        ) as server:
            server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
        server.ehlo()
        server.starttls(context=context)
        server.ehlo()
        server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(message)


def send_message(message: EmailMessage, settings: RuntimeSettings) -> None:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            _send_once(message, settings)
            return
        except (OSError, smtplib.SMTPException) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2**attempt)
    raise MailError("SMTP 投递失败，已重试 3 次") from last_error

