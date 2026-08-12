import networkx as nx
from datetime import datetime, timedelta
from typing import Any

def _find_velocity_paths_from_edge(
    graph: nx.MultiDiGraph,
    u: str,
    v: str,
    key: str,
    data: dict[str, Any],
    first_timestamp: datetime,
    max_hours: float,
    current_path: list[tuple[str, str, str, dict[str, Any]]],
    visited_nodes: set[str]
) -> list[list[tuple[str, str, str, dict[str, Any]]]]:
    """Recursively crawls the graph to find all chronological paths matching the time-window constraint."""
    current_path.append((u, v, key, data))
    visited_nodes.add(v)
    
    current_time = data.get("timestamp")
    if not isinstance(current_time, datetime):
        try:
            current_time = datetime.fromisoformat(str(current_time))
        except Exception:
            return [current_path]

    paths = [current_path]
    max_duration = timedelta(hours=max_hours)

    for next_u, next_v, next_key, next_data in graph.out_edges(v, keys=True, data=True):
        if next_v in visited_nodes:
            continue

        next_time = next_data.get("timestamp")
        if not isinstance(next_time, datetime):
            try:
                next_time = datetime.fromisoformat(str(next_time))
            except Exception:
                continue

        # Check chronology and time window bounds
        if next_time >= current_time and (next_time - first_timestamp) <= max_duration:
            sub_paths = _find_velocity_paths_from_edge(
                graph=graph,
                u=next_u,
                v=next_v,
                key=next_key,
                data=next_data,
                first_timestamp=first_timestamp,
                max_hours=max_hours,
                current_path=list(current_path),
                visited_nodes=set(visited_nodes)
            )
            paths.extend(sub_paths)

    return paths

def detect_high_velocity(graph: nx.MultiDiGraph, max_hops: int = 3, max_hours: float = 2.0) -> list[dict[str, Any]]:
    """Flags transaction sequences executing rapid forwarding across multiple distinct wallets within a short time window.
    
    Crawls chronological transaction chains to find paths of max_hops or more edges within max_hours.
    """
    flagged = []
    candidates = []

    # 1. Traverses from each starting transaction edge
    for u, v, key, data in graph.edges(keys=True, data=True):
        ts = data.get("timestamp")
        if not isinstance(ts, datetime):
            try:
                ts = datetime.fromisoformat(str(ts))
            except Exception:
                continue

        paths = _find_velocity_paths_from_edge(
            graph=graph,
            u=u,
            v=v,
            key=key,
            data=data,
            first_timestamp=ts,
            max_hours=max_hours,
            current_path=[],
            visited_nodes={u}
        )

        for path in paths:
            if len(path) >= max_hops:
                candidates.append(path)

    # 2. Filter out duplicates and sub-paths
    candidates.sort(key=len, reverse=True)
    maximal_paths = []

    for path in candidates:
        path_tx_hashes = {edge[2] for edge in path}
        is_subpath = False
        for max_path in maximal_paths:
            max_path_tx_hashes = {edge[2] for edge in max_path}
            if path_tx_hashes.issubset(max_path_tx_hashes):
                is_subpath = True
                break
        if not is_subpath:
            maximal_paths.append(path)

    # 3. Compile flagged structures
    for path in maximal_paths:
        tx_hashes = [edge[2] for edge in path]
        
        # Chronological addresses list
        involved_addresses = []
        for u, v, _, _ in path:
            if u not in involved_addresses:
                involved_addresses.append(u)
            if v not in involved_addresses:
                involved_addresses.append(v)

        hops_count = len(path)
        token = path[0][3].get("token")
        
        # Parse start and end times to compute velocity speed
        try:
            t_start = path[0][3].get("timestamp")
            t_end = path[-1][3].get("timestamp")
            if not isinstance(t_start, datetime):
                t_start = datetime.fromisoformat(str(t_start))
            if not isinstance(t_end, datetime):
                t_end = datetime.fromisoformat(str(t_end))
            
            duration_hours = max(0.01, (t_end - t_start).total_seconds() / 3600.0)
        except Exception:
            duration_hours = 1.0

        # speed: hops per hour
        speed = hops_count / duration_hours
        
        # Severity calculation
        # Base severity is 60.
        # Add velocity bonus based on speed (hops/hour): min(40, speed * 2)
        velocity_bonus = min(40.0, speed * 2.0)
        severity = int(round(min(100.0, 60.0 + velocity_bonus)))

        # Factual description
        asset_label = f"Token ({token})" if token else "native ETH"
        desc = (
            f"High velocity transaction flow detected over {hops_count} hops. Funds moved through "
            f"{len(involved_addresses)} distinct wallets [{', '.join(involved_addresses)}] within "
            f"{duration_hours:.2f} hours (speed: {speed:.1f} hops/hour, Asset: {asset_label})."
        )

        flagged.append({
            "pattern_type": "high_velocity",
            "involved_addresses": involved_addresses,
            "severity": severity,
            "description": desc,
            "evidence": {
                "tx_hashes": tx_hashes,
                "details": {
                    "hops_count": hops_count,
                    "duration_hours": duration_hours,
                    "hops_per_hour": speed,
                    "asset": token if token else "ETH",
                    "path_addresses": involved_addresses
                }
            }
        })

    return flagged
