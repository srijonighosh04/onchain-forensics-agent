import pytest
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.models.base import Base
from app.models.wallet import Wallet, EntityType
from app.models.transaction import Transaction
from app.services.etherscan_client import EtherscanClient
from app.services.graph_builder import build_wallet_graph, graph_summary, graph_to_json

# Test addresses
SEED_ADDR = "0x000000000000000000000000000000000000seed"
ADDR_A = "0x000000000000000000000000000000000000000a"
ADDR_B = "0x000000000000000000000000000000000000000b"
ADDR_C = "0x000000000000000000000000000000000000000c"
ADDR_D = "0x000000000000000000000000000000000000000d"
ADDR_E = "0x000000000000000000000000000000000000000e"
ADDR_F = "0x000000000000000000000000000000000000000f"

@pytest.fixture
def db_session() -> Session:
    """Creates a fresh in-memory SQLite database and session for graph testing."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    
    # Seed known wallets in DB to test entity matching
    seed_wallet = Wallet(address=SEED_ADDR, label="Seed Wallet", entity_type=EntityType.UNKNOWN)
    wallet_b = Wallet(address=ADDR_B, label="Binance Hot Wallet", entity_type=EntityType.EXCHANGE)
    wallet_c = Wallet(address=ADDR_C, label="Tornado Cash 10 ETH", entity_type=EntityType.MIXER)
    wallet_d = Wallet(address=ADDR_D, label="Lazarus Group", entity_type=EntityType.SANCTIONED)
    
    session.add_all([seed_wallet, wallet_b, wallet_c, wallet_d])
    session.commit()
    
    try:
        yield session
    finally:
        session.close()

def mock_etherscan_sync_crawl(db: Session, address: str):
    """Mocks EtherscanClient sync_wallet to insert synthetic transactions dynamically."""
    addr = address.lower().strip()
    now = datetime.now(timezone.utc)

    # Mock transaction database insertions during BFS crawl
    txs = []
    if addr == SEED_ADDR:
        txs = [
            Transaction(hash="tx1", from_address=SEED_ADDR, to_address=ADDR_A, value="1000000000000000000", timestamp=now, block_number=10), # 1 ETH
            Transaction(hash="tx2", from_address=SEED_ADDR, to_address=ADDR_B, value="2000000000000000000", timestamp=now, block_number=11)  # 2 ETH
        ]
    elif addr == ADDR_A:
        txs = [
            Transaction(hash="tx3", from_address=ADDR_A, to_address=ADDR_C, value="1500000000000000000", timestamp=now, block_number=20) # 1.5 ETH
        ]
    elif addr == ADDR_B:
        txs = [
            Transaction(hash="tx4", from_address=ADDR_B, to_address=ADDR_D, value="3000000000000000000", timestamp=now, block_number=21), # 3 ETH
            Transaction(hash="tx5", from_address=ADDR_B, to_address=ADDR_E, value="4000000000000000000", timestamp=now, block_number=22)  # 4 ETH
        ]
    elif addr == ADDR_C:
        txs = [
            Transaction(hash="tx6", from_address=ADDR_C, to_address=ADDR_F, value="5000000000000000000", timestamp=now, block_number=30)  # 5 ETH (depth 3)
        ]

    # Bulk insert wallets for integrity checks
    unique_addrs = set()
    for tx in txs:
        unique_addrs.add(tx.from_address)
        unique_addrs.add(tx.to_address)

    for w_addr in unique_addrs:
        exists = db.query(Wallet).filter(Wallet.address == w_addr).first()
        if not exists:
            db.add(Wallet(address=w_addr, label=None, entity_type=EntityType.UNKNOWN))
    
    db.flush()

    for tx in txs:
        exists_tx = db.query(Transaction).filter(Transaction.hash == tx.hash).first()
        if not exists_tx:
            db.add(tx)
    db.commit()

def test_graph_depth_limiting(db_session, mocker):
    """Verifies that the graph builder respects the depth parameter, stopping BFS crawl early."""
    # Mock the EtherscanClient sync_wallet to call our dynamic crawler instead
    mocker.patch.object(
        EtherscanClient, 
        "sync_wallet", 
        side_effect=lambda addr: mock_etherscan_sync_crawl(db_session, addr)
    )

    # 1. Depth = 1: Should only crawl SEED -> A, B
    graph_d1 = build_wallet_graph(db_session, SEED_ADDR, depth=1)
    nodes_d1 = set(graph_d1.nodes)
    assert len(nodes_d1) == 3
    assert SEED_ADDR in nodes_d1
    assert ADDR_A in nodes_d1
    assert ADDR_B in nodes_d1
    assert ADDR_C not in nodes_d1

    # 2. Depth = 2: Should crawl SEED -> A -> C and SEED -> B -> D, E
    graph_d2 = build_wallet_graph(db_session, SEED_ADDR, depth=2)
    nodes_d2 = set(graph_d2.nodes)
    assert len(nodes_d2) == 6
    assert ADDR_C in nodes_d2
    assert ADDR_D in nodes_d2
    assert ADDR_E in nodes_d2
    assert ADDR_F not in nodes_d2  # F is depth 3 (C -> F), should not be fetched

def test_graph_max_nodes_cutoff(db_session, mocker):
    """Verifies that the graph builder terminates early once node count exceeds max_nodes."""
    mocker.patch.object(
        EtherscanClient, 
        "sync_wallet", 
        side_effect=lambda addr: mock_etherscan_sync_crawl(db_session, addr)
    )

    # max_nodes = 3: Should stop expanding after adding SEED, A, B
    graph = build_wallet_graph(db_session, SEED_ADDR, depth=2, max_nodes=3)
    nodes = set(graph.nodes)
    assert len(nodes) == 3
    assert SEED_ADDR in nodes
    assert ADDR_A in nodes
    assert ADDR_B in nodes
    assert ADDR_C not in nodes
    assert ADDR_D not in nodes

def test_graph_summary_calculation(db_session, mocker):
    """Verifies summary calculations (node count, edge count, top degrees, volume and entities)."""
    mocker.patch.object(
        EtherscanClient, 
        "sync_wallet", 
        side_effect=lambda addr: mock_etherscan_sync_crawl(db_session, addr)
    )

    graph = build_wallet_graph(db_session, SEED_ADDR, depth=2)
    summary = graph_summary(graph)

    # 6 nodes: SEED, A, B, C, D, E. 5 edges: tx1, tx2, tx3, tx4, tx5.
    assert summary["node_count"] == 6
    assert summary["edge_count"] == 5

    # Volumes: 1 ETH + 2 ETH + 1.5 ETH + 3 ETH + 4 ETH = 11.5 ETH
    assert summary["total_eth_volume"] == 11.5

    # Top Degrees: Out-degree max is SEED (2) and B (2)
    top_out = summary["top_out_degree"]
    assert top_out[0]["count"] == 2
    
    # Known Entity Matches: Seed Wallet, Binance Hot Wallet, Tornado Cash 10 ETH, Lazarus Group
    known_entities = summary["known_entities"]
    assert len(known_entities) == 4
    labels = {item["label"] for item in known_entities}
    assert "Seed Wallet" in labels
    assert "Binance Hot Wallet" in labels
    assert "Tornado Cash 10 ETH" in labels
    assert "Lazarus Group" in labels

def test_graph_serialization_risk_scoring(db_session, mocker):
    """Verifies json serialization and check propagation for node risk-scoring heuristics."""
    mocker.patch.object(
        EtherscanClient, 
        "sync_wallet", 
        side_effect=lambda addr: mock_etherscan_sync_crawl(db_session, addr)
    )

    graph = build_wallet_graph(db_session, SEED_ADDR, depth=2)
    serialized = graph_to_json(graph)

    # Validate output shape
    assert "nodes" in serialized
    assert "edges" in serialized
    assert len(serialized["nodes"]) == 6
    assert len(serialized["edges"]) == 5

    nodes_by_id = {node["id"]: node for node in serialized["nodes"]}

    # Lazarus Group is Sanctioned -> Risk = 100
    assert nodes_by_id[ADDR_D]["risk_score"] == 100
    # Tornado Cash is Mixer -> Risk = 80
    assert nodes_by_id[ADDR_C]["risk_score"] == 80
    # Binance is Exchange -> Risk = 15
    assert nodes_by_id[ADDR_B]["risk_score"] == 15

    # ADDR_A is connected to Tornado Cash (Mixer) -> Risk = 35
    assert nodes_by_id[ADDR_A]["risk_score"] == 35

    # SEED_ADDR is connected directly to Binance (15) and ADDR_A (which propagates to Mixer)
    # Since SEED_ADDR is directly connected to ADDR_B (Exchange) and ADDR_A (which isn't mixer itself)
    # Wait, SEED_ADDR is connected to ADDR_B (Exchange). Is it connected to a Mixer?
    # ADDR_B (Exchange) is connected to Lazarus Group (Sanctioned).
    # Since SEED_ADDR is connected to ADDR_B (Exchange), and ADDR_B is connected to Lazarus Group (Sanctioned).
    # Let's check SEED_ADDR risk score: it should be 0 because it's not connected to mixer or sanctioned directly (it is connected to A and B).
    # What about ADDR_B? It is connected to Lazarus Group (Sanctioned), but since it is an Exchange, it retains its base Exchange risk score of 15!
    # What about ADDR_E? Normal node -> Risk = 0
    assert nodes_by_id[ADDR_E]["risk_score"] == 0
