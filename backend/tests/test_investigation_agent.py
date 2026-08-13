import pytest
import uuid
import json
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.base import Base
from app.models.investigation import Investigation, InvestigationStatus
from app.models.flagged_pattern import FlaggedPattern, PatternType
from app.models.wallet import Wallet, EntityType
from app.models.transaction import Transaction
from app.agents.investigation_agent import InvestigationAgent, ConfidenceLevel

# Mock Anthropic classes to avoid live API calling in unit tests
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

@pytest.fixture
def db_session():
    """Creates a fresh in-memory SQLite database and session for unit testing."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()

@pytest.fixture
def setup_data(db_session):
    """Seeds test database with mock wallet, transaction, investigation, and flagged pattern."""
    # 1. Create Wallets
    w_seed = Wallet(
        address="0xseed000000000000000000000000000000000000",
        label="Target Seed Wallet",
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
    db_session.add_all([w_seed, w_mixer])
    db_session.commit()

    # 2. Create Transaction
    tx = Transaction(
        hash="0xtx111111111111111111111111111111111111111111111111111111111111",
        from_address="0xseed000000000000000000000000000000000000",
        to_address="0xmixr000000000000000000000000000000000000",
        value="5000000000000000000",  # 5 ETH
        timestamp=datetime(2026, 8, 12, 10, 0, 0, tzinfo=timezone.utc),
        block_number=12345
    )
    db_session.add(tx)
    db_session.commit()

    # 3. Create Investigation
    investigation = Investigation(
        seed_address="0xseed000000000000000000000000000000000000",
        status=InvestigationStatus.PENDING,
        risk_score=70.0,
        report_json={
            "wallets": [
                {"address": "0xseed000000000000000000000000000000000000", "risk_score": 70, "entity_type": "unknown", "label": "Target Seed Wallet"},
                {"address": "0xmixr000000000000000000000000000000000000", "risk_score": 80, "entity_type": "mixer", "label": "Tornado Cash Pool"}
            ],
            "flagged_patterns_count": 1
        }
    )
    db_session.add(investigation)
    db_session.commit()

    # 4. Create Flagged Pattern
    pattern = FlaggedPattern(
        investigation_id=investigation.id,
        pattern_type=PatternType.MIXER_CONTACT,
        involved_addresses={"addresses": ["0xseed000000000000000000000000000000000000", "0xmixr000000000000000000000000000000000000"]},
        severity=70,
        description="Direct deposit to a mixer contract."
    )
    db_session.add(pattern)
    db_session.commit()

    return investigation.id

def test_agent_initialization_errors(db_session, setup_data, mocker):
    """Verifies agent fails correctly when invalid ID is provided or API key is missing."""
    mocker.patch("app.core.config.settings.ANTHROPIC_API_KEY", "")
    
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        InvestigationAgent(db_session, setup_data)

    mocker.patch("app.core.config.settings.ANTHROPIC_API_KEY", "test-key")
    invalid_id = uuid.uuid4()
    with pytest.raises(ValueError, match="not found"):
        InvestigationAgent(db_session, invalid_id)

def test_agent_tool_execution(db_session, setup_data, mocker):
    """Verifies that all tools execute and retrieve correct database records."""
    mocker.patch("app.core.config.settings.ANTHROPIC_API_KEY", "test-key")
    agent = InvestigationAgent(db_session, setup_data)

    # 1. get_flagged_patterns
    patterns = agent.execute_tool("get_flagged_patterns", {})
    assert len(patterns) == 1
    assert patterns[0]["pattern_type"] == "mixer_contact"
    assert patterns[0]["severity"] == 70
    assert "Direct deposit" in patterns[0]["description"]

    # 2. get_wallet_risk_score
    score_seed = agent.execute_tool("get_wallet_risk_score", {"address": "0xseed000000000000000000000000000000000000"})
    assert score_seed["risk_score"] == 70
    assert score_seed["entity_type"] == "unknown"
    assert score_seed["label"] == "Target Seed Wallet"

    # Test unknown address
    score_unknown = agent.execute_tool("get_wallet_risk_score", {"address": "0xnonexistent"})
    assert score_unknown["entity_type"] == "unknown"
    assert score_unknown["risk_score"] == 0

    # 3. get_wallet_history
    history = agent.execute_tool("get_wallet_history", {"address": "0xseed000000000000000000000000000000000000"})
    assert len(history) == 1
    assert history[0]["direction"] == "outgoing"
    assert history[0]["counterparty"] == "0xmixr000000000000000000000000000000000000"
    assert history[0]["value_eth"] == 5.0

    # 4. submit_final_report
    res = agent.execute_tool("submit_final_report", {})
    assert res == {"status": "success"}

def test_react_loop_successful_execution(db_session, setup_data, mocker):
    """Tests the full ReAct loop execution: mocks Anthropic step-by-step requests and verifies final report saving."""
    mocker.patch("app.core.config.settings.ANTHROPIC_API_KEY", "test-key")
    agent = InvestigationAgent(db_session, setup_data)

    # Setup the sequence of responses Claude will return
    responses = [
        # Step 1: Claude asks for flagged patterns
        MockMessageResponse([
            MockTextBlock("I will start by checking the flagged patterns associated with this investigation."),
            MockToolUseBlock("use-id-1", "get_flagged_patterns", {})
        ]),
        # Step 2: Claude asks for wallet transaction history
        MockMessageResponse([
            MockTextBlock("I see there is a mixer contact pattern. Let me inspect the seed wallet history."),
            MockToolUseBlock("use-id-2", "get_wallet_history", {"address": "0xseed000000000000000000000000000000000000"})
        ]),
        # Step 3: Claude submits the final report
        MockMessageResponse([
            MockTextBlock("Analyzing the transaction, 5 ETH was sent directly from the seed wallet to the mixer. I am ready to submit my final report."),
            MockToolUseBlock("use-id-3", "submit_final_report", {
                "executive_summary": "The wallet sent 5.0 ETH directly to Tornado Cash.",
                "timeline": [
                    {
                        "timestamp": "2026-08-12T10:00:00",
                        "event": "Seed wallet sent 5.0 ETH to Tornado Cash Pool",
                        "addresses_involved": ["0xseed000000000000000000000000000000000000", "0xmixr000000000000000000000000000000000000"]
                    }
                ],
                "key_findings": ["Direct interaction with Tornado Cash mixer pool."],
                "confidence_level": "high",
                "confidence_reasoning": "Clear, single-hop link to documented mixer address with substantial volume.",
                "recommended_next_steps": ["Flag the destination mixer contract for continuous monitoring."]
            })
        ])
    ]

    mock_create = mocker.patch.object(agent.client.messages, "create", side_effect=responses)

    # Run generator
    report = agent.generate_report()

    # Assert model was called 3 times
    assert mock_create.call_count == 3

    # Check that report contents match submitted data
    assert report["executive_summary"] == "The wallet sent 5.0 ETH directly to Tornado Cash."
    assert report["confidence_level"] == "high"
    assert len(report["timeline"]) == 1

    # Verify that the DB record was updated correctly
    investigation = db_session.query(Investigation).filter(Investigation.id == setup_data).first()
    assert investigation.status == InvestigationStatus.COMPLETE
    assert "report" in investigation.report_json
    assert investigation.report_json["report"]["confidence_level"] == "high"
    assert investigation.report_json["report"]["key_findings"] == ["Direct interaction with Tornado Cash mixer pool."]
