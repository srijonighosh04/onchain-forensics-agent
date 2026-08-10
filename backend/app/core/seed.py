import structlog
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.core.db import SessionLocal, engine
from app.models.wallet import Wallet, EntityType
from app.models.base import Base

logger = structlog.get_logger()

# DEMO & TESTING PURPOSE LABELS:
# The following dictionary lists well-known public Ethereum/EVM addresses 
# and their real-world documented labels. These are seeded strictly for 
# demonstration, testing, and forensic risk analysis purposes.
SEEDED_WALLETS = [
    # Exchanges
    {
        "address": "0x28C6c06298d514Db089934071355E5743bf21d60",
        "label": "Binance: Hot Wallet 1",
        "entity_type": EntityType.EXCHANGE,
    },
    {
        "address": "0xa9d1e08c7793af67e9d92fe308d5697fb81d0825",
        "label": "Coinbase: Hot Wallet",
        "entity_type": EntityType.EXCHANGE,
    },
    {
        "address": "0x267be1c1d684f78cb4f6a176c4911b741e4ffdc0",
        "label": "Kraken: Hot Wallet",
        "entity_type": EntityType.EXCHANGE,
    },
    {
        "address": "0x742d35Cc6634C0532925a3b844Bc454e4438f44e",
        "label": "Bitfinex: Hot Wallet",
        "entity_type": EntityType.EXCHANGE,
    },
    {
        "address": "0xD24400eEF8C6b43d262176465451D4D705C26b52",
        "label": "Gemini: Hot Wallet",
        "entity_type": EntityType.EXCHANGE,
    },
    
    # Mixers (Tornado Cash Contracts)
    {
        "address": "0x12D66f87A04A9E220743712cE6d9bB1B5616B8Fc",
        "label": "Tornado.Cash: 0.1 ETH Mixer Pool",
        "entity_type": EntityType.MIXER,
    },
    {
        "address": "0x47B457Ee2e16935FD245f7de41E3435471a5F425",
        "label": "Tornado.Cash: 1 ETH Mixer Pool",
        "entity_type": EntityType.MIXER,
    },
    {
        "address": "0x910cbd523d97204a534783f0a404c2e687887559",
        "label": "Tornado.Cash: 10 ETH Mixer Pool",
        "entity_type": EntityType.MIXER,
    },
    {
        "address": "0xA160cd7384A9e3Ff9697C87d853e06a3B90b561c",
        "label": "Tornado.Cash: 100 ETH Mixer Pool",
        "entity_type": EntityType.MIXER,
    },
    {
        "address": "0xd90e2f925cf1590971180622355de07e80f41893",
        "label": "Tornado.Cash: Router Contract",
        "entity_type": EntityType.MIXER,
    },

    # Sanctioned Entities
    {
        "address": "0x093059f13d8e5797304cc863004313d42e617d3d",
        "label": "Lazarus Group: Sanctioned Address 1",
        "entity_type": EntityType.SANCTIONED,
    },
    {
        "address": "0x2705b7b752932115f532a67e789d31b0c0347318",
        "label": "Lazarus Group: Ronin Validator Hack",
        "entity_type": EntityType.SANCTIONED,
    },
    {
        "address": "0x0a5e8484e1bcf030b42f6c91a3c77d6ad823e20e",
        "label": "Sanctioned Mixer-Interacting Wallet (Gitcoin Hack)",
        "entity_type": EntityType.SANCTIONED,
    },

    # Others / Infrastructure
    {
        "address": "0x1F98431c8aD98523631AE4a59f267346ea31F984",
        "label": "Uniswap V3: Factory",
        "entity_type": EntityType.UNKNOWN,
    },
    {
        "address": "0xa6B71E26C5e0845f74c812102Ca7114b6a896Bb2",
        "label": "Gnosis Safe: Proxy Factory",
        "entity_type": EntityType.UNKNOWN,
    },
]

def seed_wallets(db: Session) -> None:
    """Seeds the wallets table with the predefined well-known entities."""
    logger.info("Starting database seeding...")
    count = 0
    now = datetime.now(timezone.utc)
    
    for item in SEEDED_WALLETS:
        # Address normalization to match EVM standards (checksummed or lowercase)
        # We will preserve Etherscan's standard casing or use exact strings.
        address_lower = item["address"].strip()
        
        # Check if address already exists in database
        existing = db.query(Wallet).filter(Wallet.address == address_lower).first()
        if not existing:
            wallet = Wallet(
                address=address_lower,
                label=item["label"],
                entity_type=item["entity_type"],
                first_seen_at=now,
                last_synced_at=now,
            )
            db.add(wallet)
            count += 1
        else:
            # Update existing wallet labels
            existing.label = item["label"]
            existing.entity_type = item["entity_type"]
            existing.last_synced_at = now
    
    db.commit()
    logger.info("Database seeding complete!", records_inserted=count)

if __name__ == "__main__":
    # If run directly as a script
    db = SessionLocal()
    try:
        seed_wallets(db)
    except Exception as e:
        logger.error("Seeding failed", error=str(e))
        db.rollback()
    finally:
        db.close()
