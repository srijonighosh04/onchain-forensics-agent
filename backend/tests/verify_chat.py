import sys
import os
import uuid
import json
from datetime import datetime, timezone
import pprint

# Add backend to python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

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
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_chat.db"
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
    
    # 1. Seed data
    w_seed = Wallet(
        address="0xseed000000000000000000000000000000000000",
        label="Target Seed Wallet",
        entity_type=EntityType.UNKNOWN,
        first_seen_at=datetime.now(timezone.utc),
        last_synced_at=datetime.now(timezone.utc)
    )
    w_peel = Wallet(
        address="0xpeel000000000000000000000000000000000000",
        label="Intermediate Peel Wallet",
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
    db.add_all([w_seed, w_peel, w_mixer])
    db.commit()

    tx1 = Transaction(
        hash="0xtx111111111111111111111111111111111111111111111111111111111111",
        from_address="0xseed000000000000000000000000000000000000",
        to_address="0xpeel000000000000000000000000000000000000",
        value="10000000000000000000",  # 10 ETH
        timestamp=datetime.now(timezone.utc),
        block_number=12345
    )
    tx2 = Transaction(
        hash="0xtx222222222222222222222222222222222222222222222222222222222222",
        from_address="0xpeel000000000000000000000000000000000000",
        to_address="0xmixr000000000000000000000000000000000000",
        value="9000000000000000000",  # 9 ETH
        timestamp=datetime.now(timezone.utc),
        block_number=12346
    )
    db.add_all([tx1, tx2])
    db.commit()

    investigation = Investigation(
        seed_address="0xseed000000000000000000000000000000000000",
        status=InvestigationStatus.COMPLETE,
        risk_score=75.0,
        report_json={
            "wallets": [
                {"address": "0xseed000000000000000000000000000000000000", "risk_score": 75, "entity_type": "unknown", "label": "Target Seed Wallet"},
                {"address": "0xpeel000000000000000000000000000000000000", "risk_score": 45, "entity_type": "unknown", "label": "Intermediate Peel Wallet"},
                {"address": "0xmixr000000000000000000000000000000000000", "risk_score": 80, "entity_type": "mixer", "label": "Tornado Cash Pool"}
            ],
            "report": {
                "executive_summary": "Peeling of 10 ETH from target seed through 0xpeel into Tornado Cash mixer pool.",
                "timeline": [
                    {
                        "timestamp": "2026-08-13T08:00:00",
                        "event": "10.0 ETH transfer from seed to 0xpeel.",
                        "addresses_involved": ["0xseed000000000000000000000000000000000000", "0xpeel000000000000000000000000000000000000"]
                    },
                    {
                        "timestamp": "2026-08-13T08:15:00",
                        "event": "9.0 ETH transfer from 0xpeel to Tornado Cash.",
                        "addresses_involved": ["0xpeel000000000000000000000000000000000000", "0xmixr000000000000000000000000000000000000"]
                    }
                ],
                "key_findings": ["Peel chain detected", "Mixer contact detected"],
                "confidence_level": "high",
                "confidence_reasoning": "Direct chain path leading to Tornado Cash Mixer.",
                "recommended_next_steps": ["Flag Tornado Cash Pool interaction"]
            }
        }
    )
    db.add(investigation)
    db.commit()

    pattern = FlaggedPattern(
        id=42,
        investigation_id=investigation.id,
        pattern_type=PatternType.MIXER_CONTACT,
        involved_addresses={"addresses": ["0xseed000000000000000000000000000000000000", "0xmixr000000000000000000000000000000000000"]},
        severity=75,
        description="Seed wallet connected to Tornado Cash pool 2 hops away."
    )
    db.add(pattern)
    db.commit()
    
    inv_id = str(investigation.id)
    db.close()

    # Mock Anthropic Client Messages in the agent
    from unittest.mock import MagicMock
    import app.agents.investigation_chat as chat_agent
    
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

    # Setup sequence of Claude responses for 4 distinct questions
    responses = [
        # Answer to Q1: Why is wallet 0xseed flagged?
        # Claude calls get_pattern_evidence tool first
        MockMessageResponse([
            MockTextBlock("Let me fetch details about pattern 42 in the database to see why the seed wallet is flagged."),
            MockToolUseBlock("chat-1", "get_pattern_evidence", {"pattern_id": 42})
        ]),
        MockMessageResponse([
            MockTextBlock("Wallet 0xseed... is flagged because of a mixer contact pattern. It is linked to Tornado Cash Pool (0xmixr...) through a 2-hop connection, fanning/peeling funds eventually into Tornado Cash.")
        ]),
        
        # Answer to Q2: What's the total amount that moved through the transactions?
        # Claude calls get_wallet_connections tool
        MockMessageResponse([
            MockTextBlock("Let me fetch the transaction details for wallet 0xseed..."),
            MockToolUseBlock("chat-2", "get_wallet_connections", {"address": "0xseed000000000000000000000000000000000000"})
        ]),
        MockMessageResponse([
            MockTextBlock("A total of 10.0 ETH left the seed wallet in a transaction fanning out to 0xpeel..., which subsequently moved 9.0 ETH into Tornado Cash. So, a total flow of 10.0 ETH fanned out initially.")
        ]),
        
        # Answer to Q3: Which wallet in this graph has the highest risk score and why?
        # Claude does not need tools (reads workspace context)
        MockMessageResponse([
            MockTextBlock("In the investigation graph, the wallet with the highest risk score is the Tornado Cash Pool (0xmixr000000000000000000000000000000000000) with a risk score of 80. This is because it is a flagged mixer contract directly associated with money laundering activities.")
        ]),
        
        # Answer to Q4: Can you tell me about the transaction history of wallet 0xnonexistent?
        # Claude calls get_wallet_connections first
        MockMessageResponse([
            MockTextBlock("Let me check if wallet 0xnonexistent... has any history in our database."),
            MockToolUseBlock("chat-3", "get_wallet_connections", {"address": "0xnonexistent"})
        ]),
        MockMessageResponse([
            MockTextBlock("Wallet 0xnonexistent is outside the scope of the current graph/investigation. It has no transaction connections in this database, and I cannot speculate about its activities.")
        ]),
    ]
    mock_messages.create.side_effect = responses
    mock_client.messages = mock_messages
    
    # Force mock settings
    import app.core.config as config
    config.settings.ANTHROPIC_API_KEY = "mocked-key"
    
    # Patch the constructor
    original_init = chat_agent.InvestigationChatAgent.__init__
    def patched_init(self, db, investigation_id):
        original_init(self, db, investigation_id)
        self.client = mock_client
        
    chat_agent.InvestigationChatAgent.__init__ = patched_init

    # Call TestClient
    client = TestClient(app)
    
    questions = [
        "Why is wallet 0xseed000000000000000000000000000000000000 flagged?",
        "What's the total amount that moved through the transactions?",
        "Which wallet in this graph has the highest risk score and why?",
        "Can you tell me about the transaction history of wallet 0xnonexistent?"
    ]
    
    conversation_history = []
    
    for i, q in enumerate(questions):
        print(f"\n--- [Conversation Turn {i+1}] ---")
        print(f"User: {q}")
        
        payload = {
            "message": q,
            "conversation_history": conversation_history
        }
        
        response = client.post(f"/api/investigations/{inv_id}/chat", json=payload)
        
        assert response.status_code == 200
        res_json = response.json()
        
        print(f"Agent: {res_json['response']}")
        conversation_history = res_json["conversation_history"]
        
    print("\n--- [Final Conversation State Check] ---")
    pprint.pprint(conversation_history)
    
    # Clean up DB file
    engine.dispose()
    if os.path.exists("./test_chat.db"):
        os.remove("./test_chat.db")
        print("\nCleanup completed: test_chat.db deleted.")

if __name__ == "__main__":
    main()
