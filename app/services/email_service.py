import os
import smtplib
import ssl
from email.message import EmailMessage

from dotenv import load_dotenv

load_dotenv()


class EmailConfigurationError(RuntimeError):
    pass


def _required_setting(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise EmailConfigurationError(f"{name} must be configured")
    return value


def send_email(to_email, subject, body):
    smtp_host = _required_setting("SMTP_HOST")
    smtp_username = _required_setting("SMTP_USERNAME")
    smtp_password = _required_setting("SMTP_PASSWORD")
    from_email = _required_setting("SMTP_FROM_EMAIL")
    try:
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError as error:
        raise EmailConfigurationError("SMTP_PORT must be an integer") from error
    if not 1 <= smtp_port <= 65535:
        raise EmailConfigurationError("SMTP_PORT must be between 1 and 65535")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = from_email
    message["To"] = to_email
    message.set_content(body)

    with smtplib.SMTP(
        smtp_host,
        smtp_port,
        timeout=30,
    ) as server:
        server.starttls(context=ssl.create_default_context())
        server.login(
            smtp_username,
            smtp_password,
        )
        refused_recipients = server.send_message(message)
        if refused_recipients:
            raise smtplib.SMTPRecipientsRefused(refused_recipients)

    return True
