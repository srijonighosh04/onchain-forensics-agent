import sys
import os
import uuid
from datetime import datetime, timezone
import pprint

# Add backend to python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..", "OneDrive", "Documents", "Coding", "onchain-forensics-agent", "backend")))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.core.db import get_db
from app.models.base import Base
from app.models.investigation import Investigation, InvestigationStatus
from app.models.wallet import Wallet, EntityType
from app.models.transaction import Transaction
from app.models.flagged_pattern import FlaggedPattern, PatternType

# Setup SQLite DB for TestClient
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_verify.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Re-create tables
Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

# Override get_db
def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

def main():
    db = TestingSessionLocal()
    
    # 1. Seed seed data
    w_seed = Wallet(
        address="0xseed000000000000000000000000000000000000",
        label="Manual Test Seed Wallet",
        entity_type=EntityType.UNKNOWN,
        first_seen_at=datetime.now(timezone.utc),
        last_synced_at=datetime.now(timezone.utc)
    )
    w_mixer = Wallet(
        address="0xmixr000000000000000000000000000000000000",
        label="Tornado Cash Pool",
        entity_type=EntityType.MIXER,
        first_seen_at=datetime.now(timezone.utc),
        last_synced_at=datetime.now(timezone.utc)
    )
    db.add_all([w_seed, w_mixer])
    db.commit()

    tx = Transaction(
        hash="0xtx111111111111111111111111111111111111111111111111111111111111",
        from_address="0xseed000000000000000000000000000000000000",
        to_address="0xmixr000000000000000000000000000000000000",
        value="5000000000000000000",
        timestamp=datetime.now(timezone.utc),
        block_number=12345
    )
    db.add(tx)
    db.commit()

    investigation = Investigation(
        seed_address="0xseed000000000000000000000000000000000000",
        status=InvestigationStatus.PENDING,
        risk_score=70.0,
        report_json={
            "wallets": [
                {"address": "0xseed000000000000000000000000000000000000", "risk_score": 70, "entity_type": "unknown", "label": "Manual Test Seed Wallet"},
                {"address": "0xmixr000000000000000000000000000000000000", "risk_score": 80, "entity_type": "mixer", "label": "Tornado Cash Pool"}
            ]
        }
    )
    db.add(investigation)
    db.commit()

    pattern = FlaggedPattern(
        investigation_id=investigation.id,
        pattern_type=PatternType.MIXER_CONTACT,
        involved_addresses={"addresses": ["0xseed000000000000000000000000000000000000", "0xmixr000000000000000000000000000000000000"]},
        severity=70,
        description="Direct deposit to a mixer contract."
    )
    db.add(pattern)
    db.commit()
    
    inv_id = str(investigation.id)
    db.close()

    # Mock Anthropic Client Messages in the agent
    from unittest.mock import MagicMock
    import app.agents.investigation_agent as inv_agent
    
    mock_client = MagicMock()
    mock_messages = MagicMock()
    
    class MockTextBlock:
        def __init__(self, text):
            self.type = "text"
            self.text = text

    class MockToolUseBlock:
        def __init__(self, id_, name, input_):
            self.type = "tool_use"
            self.id = id_
            self.name = name
            self.input = input_

    class MockMessageResponse:
        def __init__(self, content):
            self.content = content

    mock_messages.create.side_effect = [
        MockMessageResponse([
            MockTextBlock("Checking patterns..."),
            MockToolUseBlock("use-1", "get_flagged_patterns", {})
        ]),
        MockMessageResponse([
            MockTextBlock("Submitting report..."),
            MockToolUseBlock("use-2", "submit_final_report", {
                "executive_summary": "Suspicious interaction with Tornado Cash mixer pool detected.",
                "timeline": [
                    {
                        "timestamp": "2026-08-13T08:00:00",
                        "event": "Deposit of 5 ETH directly to mixer.",
                        "addresses_involved": ["0xseed000000000000000000000000000000000000", "0xmixr000000000000000000000000000000000000"]
                    }
                ],
                "key_findings": ["Direct mixer contact flagged."],
                "confidence_level": "high",
                "confidence_reasoning": "Immediate deposit to Tornado Cash.",
                "recommended_next_steps": ["Block addresses."]
            })
        ])
    ]
    mock_client.messages = mock_messages
    
    # Force mock client settings
    import app.core.config as config
    config.settings.ANTHROPIC_API_KEY = "mocked-key"
    
    # Patch the constructor
    original_init = inv_agent.InvestigationAgent.__init__
    def patched_init(self, db, investigation_id):
        original_init(self, db, investigation_id)
        self.client = mock_client
        
    inv_agent.InvestigationAgent.__init__ = patched_init

    # 2. Call endpoint
    client = TestClient(app)
    print(f"Triggering report generation for investigation {inv_id}...")
    response = client.post(f"/api/investigations/{inv_id}/generate-report")
    
    print(f"Status Code: {response.status_code}")
    print("Response JSON:")
    pprint.pprint(response.json())
    
    # Assertions
    assert response.status_code == 200
    res_json = response.json()
    assert res_json["confidence_level"] == "high"
    assert "tornado" in res_json["executive_summary"].lower()
    
    # Check DB state
    db = TestingSessionLocal()
    updated_inv = db.query(Investigation).filter(Investigation.id == uuid.UUID(inv_id)).first()
    print(f"\nUpdated Investigation Status: {updated_inv.status}")
    print("Updated Report JSON content:")
    pprint.pprint(updated_inv.report_json)
    db.close()
    
    # Clean up DB file
    engine.dispose()
    if os.path.exists("./test_verify.db"):
        os.remove("./test_verify.db")
        print("\nCleanup completed: test_verify.db deleted.")

if __name__ == "__main__":
    main()
