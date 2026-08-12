import pytest
import networkx as nx
from datetime import datetime, timezone, timedelta

from app.models.wallet import EntityType
from app.services.detectors.fan_out_in import detect_fan_out_in
from app.services.detectors.mixer_contact import detect_mixer_contact
from app.services.detectors.high_velocity import detect_high_velocity
from app.services.detectors import combine_and_score

# Test addresses
SENDER = "0x0000000000000000000000000000000000000001"
EXCHANGE = "0x00000000000000000000000000000000000000ex"
MIXER = "0x000000000000000000000000000000000000mixr"
SANCTIONED = "0x000000000000000000000000000000000000sanc"
ADDR_A = "0x000000000000000000000000000000000000000a"
ADDR_B = "0x000000000000000000000000000000000000000b"
ADDR_C = "0x000000000000000000000000000000000000000c"
ADDR_D = "0x000000000000000000000000000000000000000d"

def test_detect_fan_out_in():
    """Confirms fan-out/in triggers on high degrees, but ignores exchanges."""
    graph = nx.MultiDiGraph()
    now = datetime(2026, 8, 12, 10, 0, 0, tzinfo=timezone.utc)

    # Add SENDER (normal wallet) fanning out to 18 different wallets (threshold is 15)
    for i in range(18):
        recipient = f"0xrec{i:02d}"
        graph.add_node(recipient, entity_type=EntityType.UNKNOWN)
        graph.add_edge(SENDER, recipient, key=f"out_{i}", value="1000", timestamp=now)

    # Add EXCHANGE fanning out to 30 wallets (should NOT trigger)
    graph.add_node(EXCHANGE, entity_type=EntityType.EXCHANGE)
    for i in range(30):
        recipient = f"0xexrec{i:02d}"
        graph.add_node(recipient, entity_type=EntityType.UNKNOWN)
        graph.add_edge(EXCHANGE, recipient, key=f"ex_{i}", value="1000", timestamp=now)

    # 1. Test regular fan-out trigger
    flagged = detect_fan_out_in(graph, degree_threshold=15, window_hours=48)
    assert len(flagged) == 1
    pattern = flagged[0]
    assert pattern["pattern_type"] == "fan_out_in"
    assert pattern["evidence"]["details"]["type"] == "fan_out"
    assert pattern["evidence"]["details"]["origin_wallet"] == SENDER
    # 18 recipients - 15 threshold = 3. Severity: 50 + 3 * 2 = 56
    assert pattern["severity"] == 56

    # 2. Test below threshold (e.g. threshold 20)
    flagged_high = detect_fan_out_in(graph, degree_threshold=20, window_hours=48)
    assert len(flagged_high) == 0

def test_detect_mixer_contact():
    """Confirms mixer/sanctioned contact flags 1-hop and 2-hop distances with correct severities."""
    graph = nx.MultiDiGraph()

    # Setup topology: SANCTIONED <-> ADDR_A <-> ADDR_B <-> MIXER <-> ADDR_C
    graph.add_node(SANCTIONED, entity_type=EntityType.SANCTIONED)
    graph.add_node(MIXER, entity_type=EntityType.MIXER)
    graph.add_node(ADDR_A, entity_type=EntityType.UNKNOWN)
    graph.add_node(ADDR_B, entity_type=EntityType.UNKNOWN)
    graph.add_node(ADDR_C, entity_type=EntityType.UNKNOWN)

    # Add edges
    graph.add_edge(SANCTIONED, ADDR_A, key="tx_s1", value="1000")
    graph.add_edge(ADDR_A, ADDR_B, key="tx_ab", value="1000")
    graph.add_edge(ADDR_B, MIXER, key="tx_bm", value="1000")
    graph.add_edge(MIXER, ADDR_C, key="tx_mc", value="1000")

    flagged = detect_mixer_contact(graph)
    
    # Non-threat nodes: ADDR_A, ADDR_B, ADDR_C.
    # ADDR_A: distance 1 to SANCTIONED (100 severity) & distance 2 to MIXER (40 severity) -> SANCTIONED direct wins (100)
    # ADDR_B: distance 1 to MIXER (70 severity) & distance 2 to SANCTIONED (70 severity) -> either works (70)
    # ADDR_C: distance 1 to MIXER (70 severity) -> MIXER direct wins (70)
    # Total flagged wallets: 3
    assert len(flagged) == 3

    by_wallet = {p["evidence"]["details"]["origin_wallet"]: p for p in flagged}
    
    # ADDR_A has direct contact (d=1) to Sanctioned -> severity 100
    assert by_wallet[ADDR_A]["severity"] == 100
    assert by_wallet[ADDR_A]["evidence"]["details"]["contact_wallet"] == SANCTIONED

    # ADDR_C has direct contact (d=1) to Mixer -> severity 70
    assert by_wallet[ADDR_C]["severity"] == 70
    assert by_wallet[ADDR_C]["evidence"]["details"]["contact_wallet"] == MIXER

    # ADDR_B has direct contact (d=1) to Mixer -> severity 70, or indirect to Sanctioned
    assert by_wallet[ADDR_B]["severity"] == 70

def test_detect_high_velocity():
    """Confirms high velocity crawls chronological edges within the window limit."""
    graph = nx.MultiDiGraph()
    now = datetime(2026, 8, 12, 10, 0, 0, tzinfo=timezone.utc)

    # Add path: ADDR_A -> ADDR_B -> ADDR_C -> ADDR_D (3 hops)
    # All transfers occur within 15 minutes (0.25 hours) total
    graph.add_edge(ADDR_A, ADDR_B, key="v1", value="1000", timestamp=now)
    graph.add_edge(ADDR_B, ADDR_C, key="v2", value="1000", timestamp=now + timedelta(minutes=5))
    graph.add_edge(ADDR_C, ADDR_D, key="v3", value="1000", timestamp=now + timedelta(minutes=15))

    # 1. Triggers high velocity (3 hops within 2 hours)
    flagged = detect_high_velocity(graph, max_hops=3, max_hours=2.0)
    assert len(flagged) == 1
    pattern = flagged[0]
    assert pattern["pattern_type"] == "high_velocity"
    assert pattern["involved_addresses"] == [ADDR_A, ADDR_B, ADDR_C, ADDR_D]
    
    # Speed: 3 hops / 0.25 hours = 12 hops/hour.
    # Severity: base 60 + min(40, 12 * 2 = 24) = 84
    assert pattern["severity"] == 84

    # 2. Does NOT trigger if window is too small (e.g. 5 minutes, but total is 15 minutes)
    flagged_tight = detect_high_velocity(graph, max_hops=3, max_hours=0.1)  # 6 mins
    assert len(flagged_tight) == 0

def test_combine_and_score_aggregation():
    """Confirms that combine_and_score aggregates multiple alerts using the decay combination formula."""
    all_nodes = [ADDR_A, ADDR_B]
    
    # ADDR_A triggers two patterns:
    # 1. mixer_contact (severity 70)
    # 2. structuring (severity 60)
    # ADDR_B triggers one: structuring (severity 50)
    mock_patterns = [
        {
            "pattern_type": "mixer_contact",
            "involved_addresses": [ADDR_A],
            "severity": 70,
            "description": "direct mixer contact",
            "evidence": {"tx_hashes": ["t1"]}
        },
        {
            "pattern_type": "structuring",
            "involved_addresses": [ADDR_A],
            "severity": 60,
            "description": "structuring behavior",
            "evidence": {"tx_hashes": ["t2", "t3"]}
        },
        {
            "pattern_type": "structuring",
            "involved_addresses": [ADDR_B],
            "severity": 50,
            "description": "structuring behavior",
            "evidence": {"tx_hashes": ["t4"]}
        }
    ]

    results = combine_and_score(mock_patterns, all_nodes)
    
    # 1. Pattern lists are preserved
    assert len(results["flagged_patterns"]) == 3

    # 2. Wallet scoring matches the decay combination formula
    # ADDR_B score: 50 (only 1 pattern)
    # ADDR_A score: s_max = 70, s_second = 60, s_others = 0.
    # Score = 70 + (100 - 70) * (0.25 * 60 / 100) = 70 + 30 * 0.15 = 70 + 4.5 = 74.5 -> round to 75
    wallets_by_addr = {w["address"]: w["risk_score"] for w in results["wallets"]}
    assert wallets_by_addr[ADDR_B] == 50
    assert wallets_by_addr[ADDR_A] == 75

    # 3. Output is sorted by risk score descending
    assert results["wallets"][0]["address"] == ADDR_A
    assert results["wallets"][1]["address"] == ADDR_B
