import enum
from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base

class EntityType(str, enum.Enum):
    EXCHANGE = "exchange"
    MIXER = "mixer"
    SANCTIONED = "sanctioned"
    UNKNOWN = "unknown"

class Wallet(Base):
    __tablename__ = "wallets"

    # EVM address is 42 characters (including '0x')
    address: Mapped[str] = mapped_column(String(42), primary_key=True, index=True)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        server_default=func.now(), 
        nullable=False
    )
    last_synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        server_default=func.now(), 
        onupdate=func.now(), 
        nullable=False
    )
    label: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    entity_type: Mapped[Optional[EntityType]] = mapped_column(
        SQLEnum(EntityType, name="entity_type_enum"), 
        nullable=True
    )
