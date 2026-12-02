from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from kombu.exceptions import OperationalError
from pymongo.errors import DuplicateKeyError

from app.database.connection import (
    campaigns_collection,
    contacts_collection,
    deliveries_collection,
)
from app.workers.email_tasks import send_campaign_email

router = APIRouter(tags=["Email Delivery"])


def _queue_delivery(delivery_id: str) -> None:
    try:
        send_campaign_email.delay(delivery_id)
    except (OperationalError, OSError) as error:
        deliveries_collection.update_one(
            {"_id": delivery_id},
            {
                "$set": {
                    "status": "FAILED",
                    "last_error": f"Unable to queue delivery: {error}",
                    "updated_at": datetime.now(UTC),
                },
            },
        )
        raise HTTPException(
            status_code=503,
            detail="Unable to queue delivery",
        ) from error


@router.post("/api/v1/campaigns/{campaign_id}/send")
def send_campaign(campaign_id: str):
    campaign = campaigns_collection.find_one({
        "_id": campaign_id,
    })
    if not campaign:
        raise HTTPException(
            status_code=404,
            detail="Campaign not found",
        )
    if campaign["status"] != "DRAFT":
        raise HTTPException(
            status_code=400,
            detail="Only draft campaigns can be sent",
        )

    contacts = list(contacts_collection.find({
        "is_subscribed": True,
    }))
    if not contacts:
        raise HTTPException(
            status_code=400,
            detail="No subscribed contacts available",
        )

    delivery_ids = []
    for contact in contacts:
        contact_id = str(contact["_id"])
        existing = deliveries_collection.find_one({
            "campaign_id": campaign_id,
            "contact_id": contact_id,
        })
        if existing:
            continue

        delivery_id = str(uuid4())
        try:
            deliveries_collection.insert_one({
                "_id": delivery_id,
                "campaign_id": campaign_id,
                "contact_id": contact_id,
                "status": "QUEUED",
                "retry_count": 0,
                "created_at": datetime.now(UTC),
            })
        except DuplicateKeyError:
            continue

        _queue_delivery(delivery_id)
        delivery_ids.append(delivery_id)

    return {
        "message": "Campaign queued for delivery",
        "campaign_id": campaign_id,
        "queued_count": len(delivery_ids),
        "delivery_ids": delivery_ids,
    }


@router.get("/api/v1/campaigns/{campaign_id}/deliveries")
def get_campaign_deliveries(
    campaign_id: str,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    campaign = campaigns_collection.find_one({
        "_id": campaign_id,
    })
    if not campaign:
        raise HTTPException(
            status_code=404,
            detail="Campaign not found",
        )

    deliveries = list(
        deliveries_collection.find({
            "campaign_id": campaign_id,
        })
        .skip(skip)
        .limit(limit)
    )
    for delivery in deliveries:
        delivery["_id"] = str(delivery["_id"])

    return {
        "campaign_id": campaign_id,
        "total": deliveries_collection.count_documents({
            "campaign_id": campaign_id,
        }),
        "deliveries": deliveries,
    }


@router.get("/api/v1/deliveries/{delivery_id}")
def get_delivery(delivery_id: str):
    delivery = deliveries_collection.find_one({
        "_id": delivery_id,
    })
    if not delivery:
        raise HTTPException(
            status_code=404,
            detail="Delivery record not found",
        )

    delivery["_id"] = str(delivery["_id"])
    return delivery


@router.post("/api/v1/deliveries/{delivery_id}/retry")
def retry_delivery(delivery_id: str):
    delivery = deliveries_collection.find_one({
        "_id": delivery_id,
    })
    if not delivery:
        raise HTTPException(
            status_code=404,
            detail="Delivery not found",
        )
    if delivery["status"] != "FAILED":
        raise HTTPException(
            status_code=400,
            detail="Only failed deliveries can be retried",
        )

    result = deliveries_collection.update_one(
        {
            "_id": delivery_id,
            "status": "FAILED",
        },
        {
            "$set": {
                "status": "QUEUED",
                "last_error": None,
                "retry_count": 0,
                "updated_at": datetime.now(UTC),
            },
        },
    )
    if result.modified_count == 0:
        raise HTTPException(
            status_code=400,
            detail="Only failed deliveries can be retried",
        )

    _queue_delivery(delivery_id)
    return {
        "message": "Delivery retry queued successfully",
        "delivery_id": delivery_id,
        "status": "QUEUED",
    }
