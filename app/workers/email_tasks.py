import smtplib
from datetime import UTC, datetime

from bson import ObjectId

from app.database.connection import (
    campaigns_collection,
    contacts_collection,
    deliveries_collection,
)
from app.services.email_service import EmailConfigurationError, send_email
from app.workers.celery_app import celery_app


@celery_app.task(
    bind=True,
    max_retries=3,
)
def send_campaign_email(self, delivery_id):
    delivery = deliveries_collection.find_one({
        "_id": delivery_id,
    })
    if not delivery:
        return {"status": "NOT_FOUND"}
    if delivery["status"] in ("SENT", "CANCELLED"):
        return {"status": delivery["status"]}
    if delivery["status"] not in ("QUEUED", "RETRYING"):
        return {"status": delivery["status"]}

    campaign = campaigns_collection.find_one({
        "_id": delivery["campaign_id"],
    })
    if not campaign:
        deliveries_collection.update_one(
            {"_id": delivery_id},
            {
                "$set": {
                    "status": "FAILED",
                    "last_error": "Campaign not found",
                    "updated_at": datetime.now(UTC),
                },
            },
        )
        return {"status": "FAILED", "error": "Campaign not found"}

    contact_id = str(delivery["contact_id"])
    contact_key = (
        ObjectId(contact_id)
        if ObjectId.is_valid(contact_id)
        else contact_id
    )
    contact = contacts_collection.find_one({
        "_id": contact_key,
    })
    if not contact:
        deliveries_collection.update_one(
            {"_id": delivery_id},
            {
                "$set": {
                    "status": "FAILED",
                    "last_error": "Contact not found",
                    "updated_at": datetime.now(UTC),
                },
            },
        )
        return {"status": "FAILED", "error": "Contact not found"}

    if not contact.get("is_subscribed", False):
        deliveries_collection.update_one(
            {"_id": delivery_id},
            {
                "$set": {
                    "status": "CANCELLED",
                    "last_error": "Contact is not subscribed",
                    "updated_at": datetime.now(UTC),
                },
            },
        )
        return {"status": "CANCELLED"}

    email = contact.get("email")
    subject = campaign.get("subject")
    body = campaign.get("body")
    if not all(
        isinstance(value, str) and value.strip()
        for value in (email, subject, body)
    ):
        error_message = "Contact email or campaign content is missing"
        deliveries_collection.update_one(
            {"_id": delivery_id},
            {
                "$set": {
                    "status": "FAILED",
                    "last_error": error_message,
                    "updated_at": datetime.now(UTC),
                },
            },
        )
        return {
            "delivery_id": delivery_id,
            "status": "FAILED",
            "error": error_message,
        }

    try:
        send_email(email, subject, body)
    except (EmailConfigurationError, ValueError) as error:
        deliveries_collection.update_one(
            {"_id": delivery_id},
            {
                "$set": {
                    "status": "FAILED",
                    "last_error": str(error),
                    "updated_at": datetime.now(UTC),
                },
            },
        )
        return {
            "delivery_id": delivery_id,
            "status": "FAILED",
            "error": str(error),
        }
    except (OSError, smtplib.SMTPException) as error:
        retry_count = min(self.request.retries + 1, self.max_retries)
        is_final_attempt = self.request.retries >= self.max_retries
        status = "FAILED" if is_final_attempt else "RETRYING"
        deliveries_collection.update_one(
            {"_id": delivery_id},
            {
                "$set": {
                    "status": status,
                    "retry_count": retry_count,
                    "last_error": str(error),
                    "updated_at": datetime.now(UTC),
                },
            },
        )

        if is_final_attempt:
            return {
                "delivery_id": delivery_id,
                "status": "FAILED",
                "error": str(error),
            }

        raise self.retry(
            args=(delivery_id,),
            exc=error,
            countdown=30 * (2 ** self.request.retries),
        )

    deliveries_collection.update_one(
        {"_id": delivery_id},
        {
            "$set": {
                "status": "SENT",
                "last_error": None,
                "sent_at": datetime.now(UTC),
                "updated_at": datetime.now(UTC),
            },
        },
    )
    return {
        "delivery_id": delivery_id,
        "status": "SENT",
    }
