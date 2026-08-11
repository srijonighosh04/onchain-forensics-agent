import time
import pytest
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.models.base import Base
from app.models.wallet import Wallet, EntityType
from app.models.transaction import Transaction
from app.services.etherscan_client import (
    EtherscanClient,
    EtherscanRateLimitError,
    EtherscanInvalidAddressError,
    EtherscanAPIError
)

# Test EVM addresses
TEST_ADDRESS = "0x910cbd523d97204a534783f0a404c2e687887559"
FROM_ADDRESS = "0x12d66f87a04a9e220743712ce6d9bb1b5616b8fc"
TO_ADDRESS = "0x3f5ce5fbfe3e9af3971dd833d26ba9b5c936f0be"
TOKEN_ADDRESS = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"

@pytest.fixture
def db_session() -> Session:
    """Creates a fresh in-memory SQLite database and session for unit testing."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()

def test_rate_limiter_spacing(db_session, mocker):
    """Verifies that EtherscanClient limits request spacing and triggers sleep."""
    mock_sleep = mocker.patch("time.sleep")
    client = EtherscanClient(db_session, api_key="test_key")

    # Reset class level timestamp to 1 second in the past
    EtherscanClient._last_request_time = time.time() - 1.0

    # Trigger wait manually
    client._wait_for_rate_limit()

    # The second wait should trigger a sleep because 0.2s has not elapsed
    client._wait_for_rate_limit()
    mock_sleep.assert_called_once()
    
    # Assert it calculated a sleep duration of less than 0.2s but greater than 0
    args, _ = mock_sleep.call_args
    assert 0 < args[0] <= 0.2

def test_make_request_status_errors(db_session, mocker):
    """Verifies that status '0' errors are correctly mapped to exceptions."""
    client = EtherscanClient(db_session, api_key="test_key")

    # Mock response with rate limit error
    mock_response = mocker.Mock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "status": "0",
        "message": "NOTOK",
        "result": "Max rate limit reached"
    }
    mocker.patch("httpx.get", return_value=mock_response)

    with pytest.raises(EtherscanRateLimitError):
        client.get_balance(TEST_ADDRESS)

    # Mock response with invalid address error
    mock_response.json.return_value = {
        "status": "0",
        "message": "NOTOK",
        "result": "Invalid address hash"
    }
    with pytest.raises(EtherscanInvalidAddressError):
        client.get_balance(TEST_ADDRESS)

    # Mock response with general api error
    mock_response.json.return_value = {
        "status": "0",
        "message": "NOTOK",
        "result": "Some general api error occurred"
    }
    with pytest.raises(EtherscanAPIError):
        client.get_balance(TEST_ADDRESS)

    # Mock empty transaction results (returns empty list, no error)
    mock_response.json.return_value = {
        "status": "0",
        "message": "No transactions found",
        "result": []
    }
    res = client.get_normal_transactions(TEST_ADDRESS)
    assert res == []

def test_sync_wallet_normal_flow(db_session, mocker):
    """Tests full wallet synchronization: parses transactions and inserts into database."""
    client = EtherscanClient(db_session, api_key="test_key")

    # Mock API returns
    normal_mock = [
        {
            "blockNumber": "100",
            "timeStamp": "1625097600",
            "hash": "0xabc123",
            "from": FROM_ADDRESS,
            "to": TEST_ADDRESS,
            "value": "1500000000000000000"
        }
    ]
    internal_mock = [
        {
            "blockNumber": "101",
            "timeStamp": "1625097700",
            "hash": "0xabc456",
            "from": TEST_ADDRESS,
            "to": TO_ADDRESS,
            "value": "500000000000000000",
            "traceId": "0"
        }
    ]
    token_mock = [
        {
            "blockNumber": "102",
            "timeStamp": "1625097800",
            "hash": "0xabc789",
            "from": TEST_ADDRESS,
            "to": TO_ADDRESS,
            "contractAddress": TOKEN_ADDRESS,
            "value": "1000000",
            "logIndex": "1"
        }
    ]
    balance_mock = "1000000000000000000"

    # Mock the EtherscanClient methods
    mocker.patch.object(client, "get_normal_transactions", return_value=normal_mock)
    mocker.patch.object(client, "get_internal_transactions", return_value=internal_mock)
    mocker.patch.object(client, "get_token_transfers", return_value=token_mock)
    mocker.patch.object(client, "get_balance", return_value=balance_mock)

    summary = client.sync_wallet(TEST_ADDRESS)

    # Assert correct returns
    assert summary["address"] == TEST_ADDRESS.lower()
    assert summary["transaction_count"] == 3
    assert summary["balance_wei"] == "1000000000000000000"
    assert summary["date_range"] is not None
    assert summary["date_range"]["start"] == datetime.fromtimestamp(1625097600, tz=timezone.utc).isoformat()
    assert summary["date_range"]["end"] == datetime.fromtimestamp(1625097800, tz=timezone.utc).isoformat()

    # Verify wallets were created in the database (Integrity constraint checks)
    wallets = db_session.query(Wallet).all()
    assert len(wallets) == 4  # Target, sender, receiver, token
    addresses = {w.address for w in wallets}
    assert TEST_ADDRESS.lower() in addresses
    assert FROM_ADDRESS.lower() in addresses
    assert TO_ADDRESS.lower() in addresses
    assert TOKEN_ADDRESS.lower() in addresses

    # Verify transactions were successfully written to database
    txs = db_session.query(Transaction).all()
    assert len(txs) == 3
    
    # Verify transaction formatting (internal suffix, token contract mapping)
    internal_tx = db_session.query(Transaction).filter(Transaction.hash.contains("-internal-")).first()
    assert internal_tx is not None
    assert internal_tx.hash == "0xabc456-internal-0"

    token_tx = db_session.query(Transaction).filter(Transaction.hash.contains("-token-")).first()
    assert token_tx is not None
    assert token_tx.token == TOKEN_ADDRESS.lower()

def test_sync_wallet_caching_logic(db_session, mocker):
    """Verifies caching: subsequent sync calls request Etherscan only from the max block + 1."""
    client = EtherscanClient(db_session, api_key="test_key")

    # Initial mock transaction at block 150
    initial_normal = [
        {
            "blockNumber": "150",
            "timeStamp": "1625097600",
            "hash": "0xabc123",
            "from": FROM_ADDRESS,
            "to": TEST_ADDRESS,
            "value": "10000000"
        }
    ]

    mock_normal = mocker.patch.object(client, "get_normal_transactions", return_value=initial_normal)
    mocker.patch.object(client, "get_internal_transactions", return_value=[])
    mocker.patch.object(client, "get_token_transfers", return_value=[])
    mocker.patch.object(client, "get_balance", return_value="0")

    # First sync: start block should be 0
    client.sync_wallet(TEST_ADDRESS)
    mock_normal.assert_called_once_with(TEST_ADDRESS.lower(), start_block=0)

    # Reset mock parameters
    mock_normal.reset_mock()
    
    # Second sync: should query with start_block = max_block + 1 (150 + 1 = 151)
    client.sync_wallet(TEST_ADDRESS)
    mock_normal.assert_called_once_with(TEST_ADDRESS.lower(), start_block=151)
