import enum
import uuid
from datetime import datetime
from typing import Optional, Any
from sqlalchemy import String, DateTime, Float, Enum as SQLEnum, UUID, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

class InvestigationStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"

class Investigation(Base):
    __tablename__ = "investigations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), 
        primary_key=True, 
        default=uuid.uuid4, 
        index=True
    )
    
    seed_address: Mapped[str] = mapped_column(String(42), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        server_default=func.now(), 
        nullable=False
    )
    
    status: Mapped[InvestigationStatus] = mapped_column(
        SQLEnum(InvestigationStatus, name="investigation_status_enum"), 
        default=InvestigationStatus.PENDING,
        nullable=False
    )
    
    risk_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Store report structured details as JSONB
    report_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
