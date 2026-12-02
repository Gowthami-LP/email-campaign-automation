from bson import ObjectId

from app.services.email_service import EmailConfigurationError
from app.workers import email_tasks
from tests.fakes import FakeCollection


def _setup_delivery(monkeypatch, is_subscribed=True):
    contact_id = ObjectId("64b000000000000000000001")
    deliveries = FakeCollection([
        {
            "_id": "delivery-1",
            "campaign_id": "campaign-1",
            "contact_id": str(contact_id),
            "status": "QUEUED",
        },
    ])
    campaigns = FakeCollection([
        {
            "_id": "campaign-1",
            "subject": "Test subject",
            "body": "Test body",
        },
    ])
    contacts = FakeCollection([
        {
            "_id": contact_id,
            "email": "recipient@example.com",
            "is_subscribed": is_subscribed,
        },
    ])
    monkeypatch.setattr(email_tasks, "deliveries_collection", deliveries)
    monkeypatch.setattr(email_tasks, "campaigns_collection", campaigns)
    monkeypatch.setattr(email_tasks, "contacts_collection", contacts)
    return deliveries


def test_email_task_marks_successful_delivery(monkeypatch):
    deliveries = _setup_delivery(monkeypatch)
    sent = []
    monkeypatch.setattr(
        email_tasks,
        "send_email",
        lambda *args: sent.append(args) or True,
    )

    result = email_tasks.send_campaign_email.run("delivery-1")

    assert result["status"] == "SENT"
    assert sent == [("recipient@example.com", "Test subject", "Test body")]
    assert deliveries.find_one({"_id": "delivery-1"})["status"] == "SENT"


def test_email_task_cancels_contact_who_unsubscribed(
    monkeypatch,
):
    deliveries = _setup_delivery(monkeypatch, is_subscribed=False)
    send_called = False

    def fail_if_sent(*args):
        nonlocal send_called
        send_called = True

    monkeypatch.setattr(email_tasks, "send_email", fail_if_sent)

    result = email_tasks.send_campaign_email.run("delivery-1")

    assert result["status"] == "CANCELLED"
    assert send_called is False
    assert deliveries.find_one({"_id": "delivery-1"})["status"] == "CANCELLED"


def test_email_task_records_retryable_smtp_failure(
    monkeypatch,
):
    deliveries = _setup_delivery(monkeypatch)

    class RetryRequested(Exception):
        pass

    def retry(**kwargs):
        assert kwargs["args"] == ("delivery-1",)
        raise RetryRequested

    def smtp_failure(*args):
        raise OSError("SMTP unavailable")

    monkeypatch.setattr(email_tasks, "send_email", smtp_failure)
    monkeypatch.setattr(email_tasks.send_campaign_email, "retry", retry)

    try:
        email_tasks.send_campaign_email.run("delivery-1")
    except RetryRequested:
        pass
    else:
        raise AssertionError("Expected the task to request a Celery retry")

    delivery = deliveries.find_one({"_id": "delivery-1"})
    assert delivery["status"] == "RETRYING"
    assert delivery["retry_count"] == 1


def test_email_task_marks_configuration_error_failed(monkeypatch):
    deliveries = _setup_delivery(monkeypatch)

    def configuration_error(*args):
        raise EmailConfigurationError("SMTP_PASSWORD must be configured")

    monkeypatch.setattr(email_tasks, "send_email", configuration_error)

    result = email_tasks.send_campaign_email.run("delivery-1")

    assert result["status"] == "FAILED"
    assert deliveries.find_one({"_id": "delivery-1"})["status"] == "FAILED"
