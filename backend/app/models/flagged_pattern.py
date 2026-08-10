import enum
import uuid
from typing import Any
from sqlalchemy import Integer, String, Text, ForeignKey, Enum as SQLEnum, UUID, CheckConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

class PatternType(str, enum.Enum):
    STRUCTURING = "structuring"
    PEEL_CHAIN = "peel_chain"
    FAN_OUT_IN = "fan_out_in"
    MIXER_CONTACT = "mixer_contact"
    HIGH_VELOCITY = "high_velocity"

class FlaggedPattern(Base):
    __tablename__ = "flagged_patterns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), 
        ForeignKey("investigations.id", ondelete="CASCADE"), 
        nullable=False,
        index=True
    )
    
    pattern_type: Mapped[PatternType] = mapped_column(
        SQLEnum(PatternType, name="pattern_type_enum"), 
        nullable=False
    )
    
    # Store array of involved address strings in a JSONB format
    involved_addresses: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    
    severity: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    # Relationships
    investigation: Mapped["Investigation"] = relationship(
        "Investigation", 
        backref="flagged_patterns"
    )

    # Database-level constraints
    __table_args__ = (
        CheckConstraint("severity >= 0 AND severity <= 100", name="chk_severity_range"),
    )
