from types import SimpleNamespace

from kombu.exceptions import OperationalError

from app.routes import delivery_routes
from tests.fakes import FakeCollection


def test_campaign_send_queues_only_subscribed_contacts(
    api_client,
    monkeypatch,
):
    campaigns = FakeCollection([
        {"_id": "campaign-1", "status": "DRAFT"},
    ])
    contacts = FakeCollection([
        {"_id": "contact-1", "email": "subscribed@example.com", "is_subscribed": True},
        {"_id": "contact-2", "email": "unsubscribed@example.com", "is_subscribed": False},
    ])
    deliveries = FakeCollection()
    queued = []

    monkeypatch.setattr(delivery_routes, "campaigns_collection", campaigns)
    monkeypatch.setattr(delivery_routes, "contacts_collection", contacts)
    monkeypatch.setattr(delivery_routes, "deliveries_collection", deliveries)
    monkeypatch.setattr(
        delivery_routes,
        "send_campaign_email",
        SimpleNamespace(delay=queued.append),
    )

    response = api_client.post("/api/v1/campaigns/campaign-1/send")

    assert response.status_code == 200
    assert response.json()["queued_count"] == 1
    assert len(queued) == 1
    assert deliveries.documents[0]["contact_id"] == "contact-1"


def test_retry_endpoint_only_queues_failed_deliveries(
    api_client,
    monkeypatch,
):
    deliveries = FakeCollection([
        {"_id": "failed", "status": "FAILED"},
        {"_id": "queued", "status": "QUEUED"},
    ])
    queued = []
    monkeypatch.setattr(delivery_routes, "deliveries_collection", deliveries)
    monkeypatch.setattr(
        delivery_routes,
        "send_campaign_email",
        SimpleNamespace(delay=queued.append),
    )

    retry = api_client.post("/api/v1/deliveries/failed/retry")
    assert retry.status_code == 200
    assert deliveries.find_one({"_id": "failed"})["status"] == "QUEUED"
    assert deliveries.find_one({"_id": "failed"})["retry_count"] == 0
    assert queued == ["failed"]

    invalid_retry = api_client.post("/api/v1/deliveries/queued/retry")
    assert invalid_retry.status_code == 400


def test_broker_failure_marks_delivery_failed(api_client, monkeypatch):
    campaigns = FakeCollection([
        {"_id": "campaign-1", "status": "DRAFT"},
    ])
    contacts = FakeCollection([
        {"_id": "contact-1", "email": "subscribed@example.com", "is_subscribed": True},
    ])
    deliveries = FakeCollection()

    def fail_to_queue(_delivery_id):
        raise OperationalError("broker unavailable")

    monkeypatch.setattr(delivery_routes, "campaigns_collection", campaigns)
    monkeypatch.setattr(delivery_routes, "contacts_collection", contacts)
    monkeypatch.setattr(delivery_routes, "deliveries_collection", deliveries)
    monkeypatch.setattr(
        delivery_routes,
        "send_campaign_email",
        SimpleNamespace(delay=fail_to_queue),
    )

    response = api_client.post("/api/v1/campaigns/campaign-1/send")

    assert response.status_code == 503
    assert deliveries.documents[0]["status"] == "FAILED"
    assert "broker unavailable" in deliveries.documents[0]["last_error"]


def test_retry_stays_failed_if_broker_is_unavailable(
    api_client,
    monkeypatch,
):
    deliveries = FakeCollection([
        {"_id": "failed", "status": "FAILED"},
    ])

    def fail_to_queue(_delivery_id):
        raise OperationalError("broker unavailable")

    monkeypatch.setattr(delivery_routes, "deliveries_collection", deliveries)
    monkeypatch.setattr(
        delivery_routes,
        "send_campaign_email",
        SimpleNamespace(delay=fail_to_queue),
    )

    response = api_client.post("/api/v1/deliveries/failed/retry")

    assert response.status_code == 503
    assert deliveries.find_one({"_id": "failed"})["status"] == "FAILED"
