from contextlib import asynccontextmanager
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging_config import configure_logging
from app.api import health, wallets, investigations

# Initialize structured logging
configure_logging(settings.ENVIRONMENT)
logger = structlog.get_logger()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup actions
    logger.info(
        "Starting On-Chain Forensics Agent backend server",
        host=settings.HOST,
        port=settings.PORT,
        environment=settings.ENVIRONMENT,
    )
    yield
    # Shutdown actions
    logger.info("Stopping On-Chain Forensics Agent backend server")

app = FastAPI(
    title="On-Chain Forensics Agent API",
    description="Backend API for tracing blockchain wallet activity and detecting money laundering.",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust as needed for production security
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(health.router, tags=["Health"])
app.include_router(wallets.router)
app.include_router(investigations.router)

@app.get("/")
async def root():
    return {"message": "Welcome to On-Chain Forensics Agent API. Go to /health for health check, or /docs for API documentation."}
