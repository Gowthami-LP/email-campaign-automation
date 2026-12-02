from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query

from app.database.connection import campaigns_collection
from app.schemas.campaign_schema import CampaignCreate, CampaignUpdate

router = APIRouter(prefix="/api/v1/campaigns", tags=["Campaigns"])


@router.post("/")
def create_campaign(payload: CampaignCreate):
    campaign = {
        "_id": str(uuid4()),
        "name": payload.name,
        "subject": payload.subject,
        "body": payload.body,
        "recipient_group": payload.recipient_group,
        "status": "DRAFT",
        "created_at": datetime.now(UTC),
    }
    campaigns_collection.insert_one(campaign)
    return {
        "message": "Campaign created successfully",
        "campaign_id": campaign["_id"],
        "status": "DRAFT",
    }


@router.get("/")
def get_all_campaigns(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    campaigns = list(
        campaigns_collection.find()
        .sort("created_at", -1)
        .skip(skip)
        .limit(limit)
    )
    for campaign in campaigns:
        campaign["_id"] = str(campaign["_id"])

    return {
        "total": campaigns_collection.count_documents({}),
        "campaigns": campaigns,
    }


@router.get("/{campaign_id}")
def get_campaign(campaign_id: str):
    campaign = campaigns_collection.find_one({
        "_id": campaign_id,
    })
    if not campaign:
        raise HTTPException(
            status_code=404,
            detail="Campaign not found",
        )

    campaign["_id"] = str(campaign["_id"])
    return campaign


@router.put("/{campaign_id}")
def update_campaign(campaign_id: str, payload: CampaignUpdate):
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
            detail="Only draft campaigns can be updated",
        )

    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No update fields provided",
        )

    result = campaigns_collection.update_one(
        {"_id": campaign_id},
        {
            "$set": {
                **update_data,
                "updated_at": datetime.now(UTC),
            },
        },
    )
    if result.matched_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Campaign not found",
        )

    return {
        "message": "Campaign updated successfully",
        "campaign_id": campaign_id,
        "status": "DRAFT",
    }


@router.delete("/{campaign_id}")
def delete_campaign(campaign_id: str):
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
            detail="Only draft campaigns can be deleted",
        )

    result = campaigns_collection.delete_one({
        "_id": campaign_id,
    })
    if result.deleted_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Campaign not found",
        )

    return {
        "message": "Campaign deleted successfully",
        "campaign_id": campaign_id,
    }
