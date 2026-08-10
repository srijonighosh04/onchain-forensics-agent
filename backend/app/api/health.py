from fastapi import APIRouter
from pydantic import BaseModel
import structlog

logger = structlog.get_logger()
router = APIRouter()

class HealthResponse(BaseModel):
    status: str
    environment: str

@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    logger.info("Health check endpoint called", path="/health")
    return HealthResponse(status="ok", environment="development")
