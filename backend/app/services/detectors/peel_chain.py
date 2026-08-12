import networkx as nx
from datetime import datetime
from typing import Any, Optional

def _find_longest_peel_from_edge(
    graph: nx.MultiDiGraph,
    u: str,
    v: str,
    key: str,
    data: dict[str, Any],
    retention_ratio: float,
    current_path: list[tuple[str, str, str, dict[str, Any]]],
    visited_nodes: set[str]
) -> list[tuple[str, str, str, dict[str, Any]]]:
    """Recursively walks outgoing edges to find the longest matching peel chain path."""
    current_path.append((u, v, key, data))
    visited_nodes.add(v)

    longest_path = list(current_path)

    # Check outgoing edges from v for next hop candidates
    for next_u, next_v, next_key, next_data in graph.out_edges(v, keys=True, data=True):
        # Prevent cycles in graph traversal
        if next_v in visited_nodes:
            continue

        # Asset/Token match check (peel chain must use the same token or both be native ETH)
        if data.get("token") != next_data.get("token"):
            continue

        try:
            v0 = float(data.get("value", 0))
            v1 = float(next_data.get("value", 0))
            if v0 <= 0:
                continue
            ratio = v1 / v0
        except (ValueError, TypeError):
            continue

        # Peel chain check: next value must represent 85% to 105% of previous value
        if retention_ratio <= ratio <= 1.05:
            path_candidate = _find_longest_peel_from_edge(
                graph=graph,
                u=next_u,
                v=next_v,
                key=next_key,
                data=next_data,
                retention_ratio=retention_ratio,
                current_path=list(current_path),
                visited_nodes=set(visited_nodes)
            )
            if len(path_candidate) > len(longest_path):
                longest_path = path_candidate

    return longest_path

def detect_peel_chain(graph: nx.MultiDiGraph, min_chain_length: int = 3, retention_ratio: float = 0.85) -> list[dict[str, Any]]:
    """Identifies potential peel chain patterns: sequentially forwarding a high ratio of funds.
    
    Crawls directed paths to locate chains of min_chain_length or more transaction hops matching 
    the retention ratio. Merges overlapping sub-chains to return maximal sequences.
    """
    flagged = []
    candidates = []

    # 1. Discover all matching peel paths from each edge
    for u, v, key, data in graph.edges(keys=True, data=True):
        path = _find_longest_peel_from_edge(
            graph=graph,
            u=u,
            v=v,
            key=key,
            data=data,
            retention_ratio=retention_ratio,
            current_path=[],
            visited_nodes={u}
        )
        # Hops count is equivalent to path edge length
        if len(path) >= min_chain_length:
            candidates.append(path)

    # 2. Filter out duplicate / sub-sequence paths to keep results clean
    # Sort paths by length in descending order to process maximal ones first
    candidates.sort(key=len, reverse=True)
    maximal_paths = []

    for path in candidates:
        path_tx_hashes = {edge[2] for edge in path}
        
        # Check if this path's transactions are already fully covered by an accepted longer path
        is_subpath = False
        for max_path in maximal_paths:
            max_path_tx_hashes = {edge[2] for edge in max_path}
            if path_tx_hashes.issubset(max_path_tx_hashes):
                is_subpath = True
                break

        if not is_subpath:
            maximal_paths.append(path)

    # 3. Formulate flagged patterns from maximal paths
    for path in maximal_paths:
        tx_hashes = [edge[2] for edge in path]
        
        # Extract unique involved addresses (nodes) in chronological sequence order
        involved_addresses = []
        for u, v, _, _ in path:
            if u not in involved_addresses:
                involved_addresses.append(u)
            if v not in involved_addresses:
                involved_addresses.append(v)

        hops_count = len(path)
        token = path[0][3].get("token")

        # Calculate values and ratios along the path for severity scoring
        ratios = []
        for i in range(len(path) - 1):
            try:
                v_curr = float(path[i][3].get("value", 0))
                v_next = float(path[i+1][3].get("value", 0))
                if v_curr > 0:
                    ratios.append(v_next / v_curr)
            except (ValueError, TypeError):
                pass

        # Base severity for minimum hops is 50.
        # Length bonus: +10 points per additional hop, capped at +40 points.
        length_bonus = min(40, (hops_count - min_chain_length) * 10)

        # Consistency bonus: up to +10 points if the forwarding ratio is highly consistent (low variance),
        # suggesting automated scripts.
        consistency_bonus = 0.0
        if len(ratios) >= 2:
            mean_ratio = sum(ratios) / len(ratios)
            variance = sum((r - mean_ratio) ** 2 for r in ratios) / len(ratios)
            std_dev = variance ** 0.5
            # Max 10 points bonus if std_dev is 0; falls to 0 points if std_dev >= 0.1
            consistency_bonus = max(0.0, min(10.0, 10.0 - (std_dev * 100.0)))

        severity = int(round(min(100.0, 50.0 + length_bonus + consistency_bonus)))

        # Factual description
        asset_label = f"Token ({token})" if token else "native ETH"
        desc = (
            f"Peel chain detected over {hops_count} hops starting from {involved_addresses[0]} "
            f"and traversing through {', '.join(involved_addresses[1:-1])} to {involved_addresses[-1]}. "
            f"Each hop forwarded between {min(ratios)*100:.1f}% and {max(ratios)*100:.1f}% of funds "
            f"(Asset: {asset_label}), consistent with peeling off small change balances."
        )

        flagged.append({
            "pattern_type": "peel_chain",
            "involved_addresses": involved_addresses,
            "severity": severity,
            "description": desc,
            "evidence": {
                "tx_hashes": tx_hashes,
                "details": {
                    "hops_count": hops_count,
                    "asset": token if token else "ETH",
                    "retention_ratios": ratios,
                    "path_addresses": involved_addresses
                }
            }
        })

    return flagged
