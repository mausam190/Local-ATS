import logging
import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage
from os import environ

logger = logging.getLogger(__name__)


def reset_sender(origin: str) -> Callable[[str, str], None]:
    host = environ.get("SMTP_HOST")
    development = environ.get("ATS_ENV") == "development"

    def send(recipient: str, token: str) -> None:
        link = f"{origin}/reset-password#token={token}"
        if not host:
            if development:
                logger.warning("Development password reset link %s", link)
            return
        message = EmailMessage()
        message["From"] = environ["SMTP_FROM"]
        message["To"] = recipient
        message["Subject"] = "Reset your Recruiting ATS password"
        message.set_content(f"To reset your password within 30 minutes, open {link}")
        try:
            with smtplib.SMTP(host, int(environ.get("SMTP_PORT", "587")), timeout=10) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                if username := environ.get("SMTP_USER"):
                    smtp.login(username, environ["SMTP_PASSWORD"])
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException):
            logger.error("Password reset email delivery failed")

    return send
