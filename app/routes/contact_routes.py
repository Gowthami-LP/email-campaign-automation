import csv
from datetime import UTC, datetime
from io import StringIO
from typing import Annotated, Any

from bson import ObjectId
from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import EmailStr, TypeAdapter, ValidationError
from pymongo.errors import DuplicateKeyError

from app.database.connection import contacts_collection
from app.schemas.contact_schema import ContactReplace, ContactUpdate

router = APIRouter(prefix="/api/v1/contacts", tags=["Contacts"])
MAX_CSV_UPLOAD_BYTES = 5 * 1024 * 1024
email_validator = TypeAdapter(EmailStr)


def _parse_contact_id(contact_id: str) -> ObjectId:
    if not ObjectId.is_valid(contact_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid contact ID",
        )
    return ObjectId(contact_id)


def _update_contact(
    contact_id: str,
    update_data: dict[str, Any],
) -> dict[str, Any]:
    object_id = _parse_contact_id(contact_id)
    contact = contacts_collection.find_one({
        "_id": object_id,
    })
    if not contact:
        raise HTTPException(
            status_code=404,
            detail="Contact not found",
        )

    if "email" in update_data:
        duplicate = contacts_collection.find_one({
            "email": update_data["email"],
            "_id": {"$ne": object_id},
        })
        if duplicate:
            raise HTTPException(
                status_code=409,
                detail="A contact with this email already exists",
            )

    try:
        result = contacts_collection.update_one(
            {"_id": object_id},
            {
                "$set": {
                    **update_data,
                    "updated_at": datetime.now(UTC),
                },
            },
        )
    except DuplicateKeyError as error:
        raise HTTPException(
            status_code=409,
            detail="A contact with this email already exists",
        ) from error
    if result.matched_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Contact not found",
        )

    updated_contact = contacts_collection.find_one({
        "_id": object_id,
    })
    if not updated_contact:
        raise HTTPException(
            status_code=404,
            detail="Contact not found",
        )

    updated_contact["_id"] = str(updated_contact["_id"])
    return updated_contact


@router.get("/")
def get_all_contacts(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    contacts = list(
        contacts_collection.find()
        .skip(skip)
        .limit(limit)
    )
    for contact in contacts:
        contact["_id"] = str(contact["_id"])

    return {
        "total": contacts_collection.count_documents({}),
        "contacts": contacts,
    }


@router.get("/stats")
def get_contact_stats():
    total = contacts_collection.count_documents({})
    subscribed = contacts_collection.count_documents({
        "is_subscribed": True,
    })
    unsubscribed = contacts_collection.count_documents({
        "is_subscribed": False,
    })

    return {
        "total_contacts": total,
        "subscribed_contacts": subscribed,
        "unsubscribed_contacts": unsubscribed,
    }


@router.get("/{contact_id}")
def get_contact(contact_id: str):
    object_id = _parse_contact_id(contact_id)
    contact = contacts_collection.find_one({
        "_id": object_id,
    })
    if not contact:
        raise HTTPException(
            status_code=404,
            detail="Contact not found",
        )

    contact["_id"] = str(contact["_id"])
    return contact


@router.put("/{contact_id}")
def replace_contact(contact_id: str, payload: ContactReplace):
    return _update_contact(
        contact_id,
        payload.model_dump(exclude_unset=True),
    )


@router.patch("/{contact_id}")
def update_contact(contact_id: str, payload: ContactUpdate):
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No update fields provided",
        )

    return _update_contact(contact_id, update_data)


@router.delete("/{contact_id}")
def delete_contact(contact_id: str):
    object_id = _parse_contact_id(contact_id)
    result = contacts_collection.delete_one({
        "_id": object_id,
    })
    if result.deleted_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Contact not found",
        )

    return {
        "message": "Contact deleted successfully",
        "contact_id": contact_id,
    }


@router.post("/upload")
async def upload_contacts(file: Annotated[UploadFile, File(...)]):
    try:
        content = await file.read(MAX_CSV_UPLOAD_BYTES + 1)
        if len(content) > MAX_CSV_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="CSV file exceeds the 5 MB upload limit",
            )
        reader = csv.DictReader(
            StringIO(content.decode("utf-8-sig")),
        )

        if not {"name", "email"}.issubset(set(reader.fieldnames or [])):
            raise ValueError("CSV must contain name and email columns")

        total = 0
        successful = 0
        invalid = 0
        duplicates = 0

        for row in reader:
            total += 1
            name = (row.get("name") or "").strip()
            raw_email = (row.get("email") or "").strip()

            if not name:
                invalid += 1
                continue

            try:
                email = str(email_validator.validate_python(raw_email)).lower()
            except ValidationError:
                invalid += 1
                continue

            existing = contacts_collection.find_one({"email": email})
            if existing:
                duplicates += 1
                continue

            try:
                contacts_collection.insert_one({
                    "name": name,
                    "email": email,
                    "is_subscribed": False,
                })
            except DuplicateKeyError:
                duplicates += 1
                continue
            successful += 1

        return {
            "total_records": total,
            "successful_records": successful,
            "duplicate_records": duplicates,
            "invalid_records": invalid,
        }
    except (UnicodeDecodeError, csv.Error, ValueError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error
