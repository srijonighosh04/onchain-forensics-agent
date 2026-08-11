from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional

from app.core.db import get_db
from app.services.etherscan_client import (
    EtherscanClient,
    EtherscanRateLimitError,
    EtherscanInvalidAddressError,
    EtherscanAPIError
)

router = APIRouter(prefix="/api/wallets", tags=["Wallets"])

class DateRangeResponse(BaseModel):
    start: Optional[str] = None
    end: Optional[str] = None

class WalletSyncResponse(BaseModel):
    address: str
    transaction_count: int
    date_range: Optional[DateRangeResponse] = None
    balance_wei: str

@router.post("/{address}/sync", response_model=WalletSyncResponse)
def sync_wallet(address: str, db: Session = Depends(get_db)):
    """Triggers a fetch and cache synchronization cycle for a target wallet address on Etherscan."""
    # EVM wallet address length sanity check
    if not address.startswith("0x") or len(address) != 42:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid EVM address format. Must start with '0x' and be 42 characters long."
        )

    client = EtherscanClient(db)
    try:
        summary = client.sync_wallet(address)
        return WalletSyncResponse(
            address=summary["address"],
            transaction_count=summary["transaction_count"],
            date_range=DateRangeResponse(
                start=summary["date_range"]["start"],
                end=summary["date_range"]["end"]
            ) if summary["date_range"] else None,
            balance_wei=summary["balance_wei"]
        )
    except EtherscanRateLimitError as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Etherscan rate limit error: {str(e)}"
        )
    except EtherscanInvalidAddressError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Etherscan address format validation error: {str(e)}"
        )
    except EtherscanAPIError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Etherscan upstream API error: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal database or sync error: {str(e)}"
        )
