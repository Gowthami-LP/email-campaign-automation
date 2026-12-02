import os

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

load_dotenv()

MONGODB_URL = os.getenv("MONGODB_URL")
DATABASE_NAME = os.getenv("DATABASE_NAME")

client = MongoClient(MONGODB_URL)
database = client[DATABASE_NAME]

contacts_collection = database["contacts"]
campaigns_collection = database["campaigns"]
deliveries_collection = database["email_deliveries"]
retry_logs_collection = database["retry_logs"]
analytics_collection = database["campaign_analytics"]


def ensure_indexes():
    contacts_collection.create_index("email", unique=True)
    deliveries_collection.create_index(
        [
            ("campaign_id", 1),
            ("contact_id", 1),
        ],
        unique=True,
    )
    deliveries_collection.create_index(
        [
            ("campaign_id", 1),
            ("status", 1),
        ],
    )


def check_database_connection():
    try:
        client.admin.command("ping")
        return True
    except PyMongoError:
        return False
