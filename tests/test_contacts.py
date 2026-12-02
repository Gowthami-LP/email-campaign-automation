from bson import ObjectId

from app.routes import contact_routes
from tests.fakes import FakeCollection


def test_contact_patch_requires_consent_to_opt_in(api_client, monkeypatch):
    contact_id = ObjectId("64b000000000000000000001")
    contacts = FakeCollection([
        {
            "_id": contact_id,
            "name": "Original",
            "email": "original@example.com",
            "is_subscribed": False,
        },
    ])
    monkeypatch.setattr(contact_routes, "contacts_collection", contacts)

    missing_consent = api_client.patch(
        f"/api/v1/contacts/{contact_id}",
        json={"is_subscribed": True},
    )
    assert missing_consent.status_code == 422

    opted_in = api_client.patch(
        f"/api/v1/contacts/{contact_id}",
        json={
            "is_subscribed": True,
            "consent_at": "2026-12-01T12:00:00Z",
            "consent_source": "website signup form",
        },
    )
    assert opted_in.status_code == 200
    assert opted_in.json()["is_subscribed"] is True
    assert opted_in.json()["name"] == "Original"


def test_contact_update_rejects_duplicate_email(api_client, monkeypatch):
    first_id = ObjectId("64b000000000000000000001")
    second_id = ObjectId("64b000000000000000000002")
    contacts = FakeCollection([
        {"_id": first_id, "name": "First", "email": "first@example.com"},
        {"_id": second_id, "name": "Second", "email": "taken@example.com"},
    ])
    monkeypatch.setattr(contact_routes, "contacts_collection", contacts)

    response = api_client.patch(
        f"/api/v1/contacts/{first_id}",
        json={"email": "TAKEN@example.com"},
    )
    assert response.status_code == 409


def test_csv_upload_validates_email_and_defaults_to_unsubscribed(
    api_client,
    monkeypatch,
):
    contacts = FakeCollection()
    monkeypatch.setattr(contact_routes, "contacts_collection", contacts)

    response = api_client.post(
        "/api/v1/contacts/upload",
        files={
            "file": (
                "contacts.csv",
                b"name,email\nAlice,alice@example.com\nAlice,alice@example.com\nInvalid,bad-email\n",
                "text/csv",
            ),
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "total_records": 3,
        "successful_records": 1,
        "duplicate_records": 1,
        "invalid_records": 1,
    }
    assert contacts.documents[0]["email"] == "alice@example.com"
    assert contacts.documents[0]["is_subscribed"] is False


def test_csv_upload_enforces_size_limit(api_client, monkeypatch):
    contacts = FakeCollection()
    monkeypatch.setattr(contact_routes, "contacts_collection", contacts)
    monkeypatch.setattr(contact_routes, "MAX_CSV_UPLOAD_BYTES", 8)

    response = api_client.post(
        "/api/v1/contacts/upload",
        files={"file": ("large.csv", b"name,email\nAlice,a@example.com", "text/csv")},
    )

    assert response.status_code == 413
