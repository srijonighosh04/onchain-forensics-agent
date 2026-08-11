import time
import httpx
import structlog
from datetime import datetime, timezone
from typing import Optional, Any
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.wallet import Wallet, EntityType
from app.models.transaction import Transaction

logger = structlog.get_logger()

class EtherscanAPIError(Exception):
    """Base exception for Etherscan API issues."""
    pass

class EtherscanRateLimitError(EtherscanAPIError):
    """Raised when Etherscan rate limit is reached (HTTP 429 or status 0 message)."""
    pass

class EtherscanInvalidAddressError(EtherscanAPIError):
    """Raised when Etherscan returns an invalid address error."""
    pass


class EtherscanClient:
    # Class-level variable to coordinate rate limit spacing across client instances
    _last_request_time = 0.0
    BASE_URL = "https://api.etherscan.io/v2/api"

    def __init__(self, db: Session, api_key: Optional[str] = None):
        self.db = db
        self.api_key = api_key or settings.ETHERSCAN_API_KEY
        if not self.api_key:
            logger.warning("No Etherscan API Key found. Rate limits will be severely restricted.")

    def _wait_for_rate_limit(self) -> None:
        """Enforces Etherscan free tier rate limits (5 requests per second max = 0.2s delay)."""
        now = time.time()
        elapsed = now - EtherscanClient._last_request_time
        if elapsed < 0.2:
            sleep_time = 0.2 - elapsed
            time.sleep(sleep_time)
        EtherscanClient._last_request_time = time.time()

    def _make_request(self, params: dict[str, Any]) -> Any:
        """Helper to call Etherscan API with rate-limiting, error handling and status checks."""
        self._wait_for_rate_limit()

        req_params = {
            **params,
            "chainid": 1,
            "apikey": self.api_key
        }

        try:
            response = httpx.get(self.BASE_URL, params=req_params, timeout=10.0)
        except Exception as e:
            logger.error("HTTP request failed", url=self.BASE_URL, error=str(e))
            raise EtherscanAPIError(f"Network error: {str(e)}")

        if response.status_code == 429:
            raise EtherscanRateLimitError("Max rate limit reached (HTTP 429)")
        if response.status_code != 200:
            raise EtherscanAPIError(f"Etherscan returned HTTP status code {response.status_code}")

        data = response.json()
        status = data.get("status")
        message = data.get("message", "")
        result = data.get("result")

        # Etherscan returns status "0" for empty results (No transactions found)
        # and also for actual errors (rate limits, invalid api keys, invalid address)
        if status == "0":
            if message == "No transactions found" or result == []:
                return []
            
            # Identify specific error classes
            result_str = str(result)
            if "Max rate limit reached" in result_str or "rate limit" in result_str.lower():
                raise EtherscanRateLimitError(result_str)
            if "Invalid address" in result_str or "invalid address" in result_str.lower():
                raise EtherscanInvalidAddressError(result_str)
            
            raise EtherscanAPIError(result_str)

        return result

    def get_normal_transactions(self, address: str, start_block: int = 0) -> list[dict]:
        """Fetch normal transactions for an address starting from start_block."""
        params = {
            "module": "account",
            "action": "txlist",
            "address": address,
            "startblock": start_block,
            "endblock": 99999999,
            "sort": "asc"
        }
        return self._make_request(params)

    def get_internal_transactions(self, address: str, start_block: int = 0) -> list[dict]:
        """Fetch internal transactions for an address starting from start_block."""
        params = {
            "module": "account",
            "action": "txlistinternal",
            "address": address,
            "startblock": start_block,
            "endblock": 99999999,
            "sort": "asc"
        }
        return self._make_request(params)

    def get_token_transfers(self, address: str, start_block: int = 0) -> list[dict]:
        """Fetch ERC20 token transfers for an address starting from start_block."""
        params = {
            "module": "account",
            "action": "tokentx",
            "address": address,
            "startblock": start_block,
            "endblock": 99999999,
            "sort": "asc"
        }
        return self._make_request(params)

    def get_balance(self, address: str) -> str:
        """Fetch native ETH balance for an address in wei."""
        params = {
            "module": "account",
            "action": "balance",
            "address": address,
            "tag": "latest"
        }
        return self._make_request(params)

    def sync_wallet(self, address: str) -> dict:
        """Performs a full fetch and cache cycle: queries missing blocks, merges into Postgres."""
        address_lower = address.lower().strip()
        logger.info("Starting sync for wallet address", address=address_lower)

        # 1. Ensure target wallet model exists
        target_wallet = self.db.query(Wallet).filter(Wallet.address == address_lower).first()
        if not target_wallet:
            target_wallet = Wallet(
                address=address_lower,
                label=None,
                entity_type=EntityType.UNKNOWN,
                first_seen_at=datetime.now(timezone.utc),
                last_synced_at=datetime.now(timezone.utc)
            )
            self.db.add(target_wallet)
            self.db.commit()

        # 2. Query DB to determine the maximum cached block number for each category
        max_block_normal = self.db.query(func.max(Transaction.block_number)).filter(
            ((Transaction.from_address == address_lower) | (Transaction.to_address == address_lower)) &
            (~Transaction.hash.contains("-internal-")) &
            (~Transaction.hash.contains("-token-"))
        ).scalar()

        max_block_internal = self.db.query(func.max(Transaction.block_number)).filter(
            ((Transaction.from_address == address_lower) | (Transaction.to_address == address_lower)) &
            (Transaction.hash.contains("-internal-"))
        ).scalar()

        max_block_token = self.db.query(func.max(Transaction.block_number)).filter(
            ((Transaction.from_address == address_lower) | (Transaction.to_address == address_lower)) &
            (Transaction.hash.contains("-token-"))
        ).scalar()

        start_block_normal = 0 if max_block_normal is None else max_block_normal + 1
        start_block_internal = 0 if max_block_internal is None else max_block_internal + 1
        start_block_token = 0 if max_block_token is None else max_block_token + 1

        logger.info(
            "Cached max block numbers found",
            normal=max_block_normal,
            internal=max_block_internal,
            token=max_block_token
        )

        # 3. Fetch missing transactions from Etherscan
        normal_txs = self.get_normal_transactions(address_lower, start_block=start_block_normal)
        internal_txs = self.get_internal_transactions(address_lower, start_block=start_block_internal)
        token_txs = self.get_token_transfers(address_lower, start_block=start_block_token)
        balance_wei = self.get_balance(address_lower)

        # 4. Extract and stage all referenced addresses to avoid foreign key errors
        unique_addresses = {address_lower}
        for tx in normal_txs + internal_txs + token_txs:
            if tx.get("from"):
                unique_addresses.add(tx["from"].lower().strip())
            if tx.get("to"):
                unique_addresses.add(tx["to"].lower().strip())
            if tx.get("contractAddress"):
                unique_addresses.add(tx["contractAddress"].lower().strip())

        # Bulk upsert all referenced wallets as unknown if not already present
        existing_wallets = {
            w.address for w in self.db.query(Wallet).filter(Wallet.address.in_(list(unique_addresses))).all()
        }
        missing_addresses = unique_addresses - existing_wallets
        
        now = datetime.now(timezone.utc)
        for missing_addr in missing_addresses:
            new_w = Wallet(
                address=missing_addr,
                label=None,
                entity_type=EntityType.UNKNOWN,
                first_seen_at=now,
                last_synced_at=now
            )
            self.db.add(new_w)
        
        if missing_addresses:
            self.db.flush()  # Push wallets to db state to resolve foreign keys

        # 5. Transform and upsert new transaction objects
        synced_count = 0
        min_timestamp = None
        max_timestamp = None

        # Helper to upsert a transaction record
        def upsert_tx(tx_hash: str, from_addr: str, to_addr: str, val: str, tok: Optional[str], ts: datetime, blk: int):
            nonlocal synced_count, min_timestamp, max_timestamp
            
            existing_tx = self.db.query(Transaction).filter(Transaction.hash == tx_hash).first()
            if not existing_tx:
                new_tx = Transaction(
                    hash=tx_hash,
                    from_address=from_addr,
                    to_address=to_addr,
                    value=val,
                    token=tok,
                    timestamp=ts,
                    block_number=blk
                )
                self.db.add(new_tx)
                synced_count += 1
                
                # Track date range
                if min_timestamp is None or ts < min_timestamp:
                    min_timestamp = ts
                if max_timestamp is None or ts > max_timestamp:
                    max_timestamp = ts

        # Process Normal Transactions
        for tx in normal_txs:
            ts = datetime.fromtimestamp(int(tx["timeStamp"]), tz=timezone.utc)
            upsert_tx(
                tx_hash=tx["hash"].lower().strip(),
                from_addr=tx["from"].lower().strip(),
                to_addr=tx["to"].lower().strip(),
                val=tx["value"],
                tok=None,
                ts=ts,
                blk=int(tx["blockNumber"])
            )

        # Process Internal Transactions
        for tx in internal_txs:
            # Internal txs share a parent hash, we make it unique in the DB using the traceId
            trace_id = tx.get("traceId", "0")
            parent_hash = tx["hash"].lower().strip()
            unique_hash = f"{parent_hash}-internal-{trace_id}"
            
            ts = datetime.fromtimestamp(int(tx["timeStamp"]), tz=timezone.utc)
            upsert_tx(
                tx_hash=unique_hash,
                from_addr=tx["from"].lower().strip(),
                to_addr=tx["to"].lower().strip(),
                val=tx["value"],
                tok=None,
                ts=ts,
                blk=int(tx["blockNumber"])
            )

        # Process Token Transfers
        for tx in token_txs:
            # Token transfers share a parent hash, we make it unique using the logIndex
            log_index = tx.get("logIndex", "0")
            parent_hash = tx["hash"].lower().strip()
            unique_hash = f"{parent_hash}-token-{log_index}"
            
            ts = datetime.fromtimestamp(int(tx["timeStamp"]), tz=timezone.utc)
            upsert_tx(
                tx_hash=unique_hash,
                from_addr=tx["from"].lower().strip(),
                to_addr=tx["to"].lower().strip(),
                val=tx["value"],
                tok=tx["contractAddress"].lower().strip(),
                ts=ts,
                blk=int(tx["blockNumber"])
            )

        # 6. Update last synced timestamp on the main wallet
        target_wallet.last_synced_at = now
        self.db.commit()

        logger.info(
            "Sync cycle finished successfully",
            address=address_lower,
            new_transactions_added=synced_count,
            balance_wei=balance_wei
        )

        return {
            "address": address_lower,
            "transaction_count": synced_count,
            "date_range": {
                "start": min_timestamp.isoformat() if min_timestamp else None,
                "end": max_timestamp.isoformat() if max_timestamp else None
            } if min_timestamp else None,
            "balance_wei": balance_wei
        }
