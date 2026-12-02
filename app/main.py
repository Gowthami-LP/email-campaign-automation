from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.database.connection import check_database_connection, ensure_indexes
from app.routes.campaign_routes import router as campaign_router
from app.routes.contact_routes import router as contact_router
from app.routes.delivery_routes import router as delivery_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_indexes()
    yield


app = FastAPI(
    title="Email Campaign Automation System",
    description="Backend APIs for bulk email campaigns, scheduling, retries and analytics",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(contact_router)
app.include_router(campaign_router)
app.include_router(delivery_router)


@app.get("/")
def home():
    return {
        "message": "Email Campaign Automation System",
        "status": "Running",
    }


@app.get("/health")
def health_check():
    if not check_database_connection():
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        )

    return {
        "status": "healthy",
    }
