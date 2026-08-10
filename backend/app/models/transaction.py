from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

class Transaction(Base):
    __tablename__ = "transactions"

    # Transaction hash is 66 characters (0x + 64 hex characters)
    hash: Mapped[str] = mapped_column(String(66), primary_key=True, index=True)
    
    from_address: Mapped[str] = mapped_column(
        String(42), 
        ForeignKey("wallets.address", ondelete="CASCADE"), 
        nullable=False, 
        index=True
    )
    to_address: Mapped[str] = mapped_column(
        String(42), 
        ForeignKey("wallets.address", ondelete="CASCADE"), 
        nullable=False, 
        index=True
    )
    
    # Store large EVM uint256 values in wei as string
    value: Mapped[str] = mapped_column(String, nullable=False)
    
    # Token contract address, or null for native ETH
    token: Mapped[Optional[str]] = mapped_column(String(42), nullable=True, index=True)
    
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    block_number: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    # Relationships (optional but useful for graph traversals)
    sender: Mapped["Wallet"] = relationship(
        "Wallet", 
        foreign_keys=[from_address], 
        backref="outgoing_transactions"
    )
    receiver: Mapped["Wallet"] = relationship(
        "Wallet", 
        foreign_keys=[to_address], 
        backref="incoming_transactions"
    )
