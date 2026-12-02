import smtplib

import pytest

from app.services import email_service


class FakeSMTP:
    def __init__(self):
        self.message = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def starttls(self, context):
        self.tls_context = context

    def login(self, username, password):
        self.credentials = (username, password)

    def send_message(self, message):
        self.message = message
        return {}


def test_send_email_uses_tls_and_reports_smtp_acceptance(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-password")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "sender@example.com")
    smtp = FakeSMTP()
    monkeypatch.setattr(
        email_service.smtplib,
        "SMTP",
        lambda host, port, timeout: smtp,
    )

    assert email_service.send_email(
        "recipient@example.com",
        "Subject",
        "Body",
    ) is True
    assert smtp.message["To"] == "recipient@example.com"
    assert smtp.message["Subject"] == "Subject"
    assert smtp.credentials == ("sender@example.com", "test-password")


def test_send_email_rejects_missing_smtp_configuration(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)

    with pytest.raises(email_service.EmailConfigurationError):
        email_service.send_email(
            "recipient@example.com",
            "Subject",
            "Body",
        )


def test_send_email_raises_when_smtp_rejects_recipient(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-password")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "sender@example.com")
    smtp = FakeSMTP()
    smtp.send_message = lambda message: {"recipient@example.com": (550, b"Rejected")}
    monkeypatch.setattr(
        email_service.smtplib,
        "SMTP",
        lambda host, port, timeout: smtp,
    )

    with pytest.raises(smtplib.SMTPRecipientsRefused):
        email_service.send_email(
            "recipient@example.com",
            "Subject",
            "Body",
        )
