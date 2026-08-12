import pytest
import networkx as nx
from datetime import datetime, timezone, timedelta

from app.services.detectors.structuring import detect_structuring
from app.services.detectors.peel_chain import detect_peel_chain

# Test EVM addresses
SENDER = "0x0000000000000000000000000000000000000001"
REC1 = "0x000000000000000000000000000000000000000a"
REC2 = "0x000000000000000000000000000000000000000b"
REC3 = "0x000000000000000000000000000000000000000c"

def test_detect_structuring_triggers():
    """Confirms structuring is flagged when 3+ transactions occur near the threshold within 24h."""
    graph = nx.MultiDiGraph()
    now = datetime(2026, 8, 11, 10, 0, 0, tzinfo=timezone.utc)

    # 3 transactions of 9.5, 9.6, and 9.7 ETH (95%, 96%, 97% of 10 ETH threshold)
    graph.add_edge(SENDER, REC1, key="tx1", value=str(int(9.5 * 1e18)), timestamp=now)
    graph.add_edge(SENDER, REC2, key="tx2", value=str(int(9.6 * 1e18)), timestamp=now + timedelta(hours=2))
    graph.add_edge(SENDER, REC3, key="tx3", value=str(int(9.7 * 1e18)), timestamp=now + timedelta(hours=4))

    # Run detector with 10 ETH threshold
    flagged = detect_structuring(graph, threshold=10.0, window_hours=24)
    
    assert len(flagged) == 1
    pattern = flagged[0]
    assert pattern["pattern_type"] == "structuring"
    assert SENDER in pattern["involved_addresses"]
    assert REC1 in pattern["involved_addresses"]
    assert REC2 in pattern["involved_addresses"]
    assert REC3 in pattern["involved_addresses"]
    assert len(pattern["involved_addresses"]) == 4
    
    # Severity should be high (close to threshold + 3 transactions)
    # Base 50 + closeness bonus (avg 9.6/10 = 0.96 -> closeness bonus = (0.96 - 0.9) / 0.1 * 20 = 12) -> severity ~ 62
    assert pattern["severity"] == 62
    assert "consistent with structuring" in pattern["description"]
    assert len(pattern["evidence"]["tx_hashes"]) == 3
    assert pattern["evidence"]["details"]["transactions_count"] == 3

def test_detect_structuring_does_not_trigger():
    """Confirms structuring is NOT flagged if transactions are too small or spread out over time."""
    graph = nx.MultiDiGraph()
    now = datetime(2026, 8, 11, 10, 0, 0, tzinfo=timezone.utc)

    # Negative case A: values are too far below threshold (e.g. 5 ETH, which is 50% below 10 ETH threshold)
    graph.add_edge(SENDER, REC1, key="tx_low1", value=str(int(5.0 * 1e18)), timestamp=now)
    graph.add_edge(SENDER, REC2, key="tx_low2", value=str(int(5.1 * 1e18)), timestamp=now + timedelta(hours=2))
    graph.add_edge(SENDER, REC3, key="tx_low3", value=str(int(5.2 * 1e18)), timestamp=now + timedelta(hours=4))

    # Negative case B: timestamps spread out too far (e.g. over 48 hours for a 24h window)
    graph.add_edge(SENDER, REC1, key="tx_spread1", value=str(int(9.5 * 1e18)), timestamp=now)
    graph.add_edge(SENDER, REC2, key="tx_spread2", value=str(int(9.6 * 1e18)), timestamp=now + timedelta(hours=25))
    graph.add_edge(SENDER, REC3, key="tx_spread3", value=str(int(9.7 * 1e18)), timestamp=now + timedelta(hours=50))

    # Run detector
    flagged_low = detect_structuring(graph, threshold=10.0, window_hours=24)
    assert len(flagged_low) == 0

def test_detect_peel_chain_triggers():
    """Confirms peel chain is flagged for sequential hops forwarding a consistent high ratio."""
    graph = nx.MultiDiGraph()
    now = datetime(2026, 8, 11, 10, 0, 0, tzinfo=timezone.utc)

    # Setup a chain: SENDER (100 ETH) -> REC1 (90 ETH) -> REC2 (81 ETH) -> REC3 (72.9 ETH)
    # Retention ratio is exactly 90% (0.90) at each hop
    graph.add_edge(SENDER, REC1, key="p1", value=str(int(100.0 * 1e18)), timestamp=now)
    graph.add_edge(REC1, REC2, key="p2", value=str(int(90.0 * 1e18)), timestamp=now + timedelta(minutes=10))
    graph.add_edge(REC2, REC3, key="p3", value=str(int(81.0 * 1e18)), timestamp=now + timedelta(minutes=20))

    # Run detector requiring min chain length of 3 hops (edges)
    flagged = detect_peel_chain(graph, min_chain_length=3, retention_ratio=0.85)

    assert len(flagged) == 1
    pattern = flagged[0]
    assert pattern["pattern_type"] == "peel_chain"
    assert len(pattern["involved_addresses"]) == 4  # 4 nodes involved in 3 hops
    assert pattern["involved_addresses"] == [SENDER, REC1, REC2, REC3]
    
    # Severity: base 50 + length bonus (0 because hops=3) + consistency bonus (10 because std_dev is 0) -> 60
    assert pattern["severity"] == 60
    assert "Peel chain detected" in pattern["description"]
    assert pattern["evidence"]["tx_hashes"] == ["p1", "p2", "p3"]
    assert pattern["evidence"]["details"]["hops_count"] == 3

def test_detect_peel_chain_does_not_trigger():
    """Confirms peel chain is NOT flagged if there are too few hops or the ratio drops off."""
    graph = nx.MultiDiGraph()
    now = datetime(2026, 8, 11, 10, 0, 0, tzinfo=timezone.utc)

    # Negative case A: Too few hops (only 2 hops, min required is 3)
    graph.add_edge(SENDER, REC1, key="short1", value=str(int(100.0 * 1e18)), timestamp=now)
    graph.add_edge(REC1, REC2, key="short2", value=str(int(90.0 * 1e18)), timestamp=now + timedelta(minutes=10))

    # Negative case B: Interrupted chain (2nd hop retention drops to 40%)
    graph.add_edge(SENDER, REC1, key="bad1", value=str(int(100.0 * 1e18)), timestamp=now)
    graph.add_edge(REC1, REC2, key="bad2", value=str(int(90.0 * 1e18)), timestamp=now + timedelta(minutes=10))
    graph.add_edge(REC2, REC3, key="bad3", value=str(int(36.0 * 1e18)), timestamp=now + timedelta(minutes=20)) # 36/90 = 40%

    # Run detector
    flagged_short = detect_peel_chain(graph, min_chain_length=3, retention_ratio=0.85)
    assert len(flagged_short) == 0
