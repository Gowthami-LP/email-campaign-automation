from app.routes import campaign_routes
from tests.fakes import FakeCollection


def test_campaign_update_is_partial_and_rejects_null(api_client, monkeypatch):
    campaigns = FakeCollection([
        {
            "_id": "campaign-1",
            "name": "Campaign One",
            "subject": "Original subject",
            "body": "Original body",
            "recipient_group": "all_customers",
            "status": "DRAFT",
        },
    ])
    monkeypatch.setattr(campaign_routes, "campaigns_collection", campaigns)

    updated = api_client.put(
        "/api/v1/campaigns/campaign-1",
        json={"subject": "New subject"},
    )
    assert updated.status_code == 200
    assert campaigns.documents[0]["subject"] == "New subject"
    assert campaigns.documents[0]["body"] == "Original body"

    null_subject = api_client.put(
        "/api/v1/campaigns/campaign-1",
        json={"subject": None},
    )
    assert null_subject.status_code == 422


def test_non_draft_campaign_cannot_be_updated_or_deleted(
    api_client,
    monkeypatch,
):
    campaigns = FakeCollection([
        {
            "_id": "campaign-sent",
            "name": "Sent Campaign",
            "subject": "Subject",
            "body": "Message body",
            "recipient_group": "all_customers",
            "status": "SENT",
        },
    ])
    monkeypatch.setattr(campaign_routes, "campaigns_collection", campaigns)

    assert api_client.put(
        "/api/v1/campaigns/campaign-sent",
        json={"subject": "Changed"},
    ).status_code == 400
    assert api_client.delete(
        "/api/v1/campaigns/campaign-sent",
    ).status_code == 400
