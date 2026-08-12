import networkx as nx
from datetime import datetime, timedelta
from typing import Any

from app.models.wallet import EntityType

def detect_fan_out_in(graph: nx.MultiDiGraph, degree_threshold: int = 15, window_hours: float = 48.0) -> list[dict[str, Any]]:
    """Flags wallets executing rapid fund fan-out (splitting) or fan-in (gathering).
    
    Excludes wallets already labeled as exchanges in the graph node attributes.
    """
    flagged = []

    for node, attrs in graph.nodes(data=True):
        # Exclude known exchange wallets
        ent_type = attrs.get("entity_type")
        if ent_type == EntityType.EXCHANGE or str(ent_type).lower() == "exchange":
            continue

        # ----------------------------------------------------
        # 1. FAN-OUT (Rapid distribution to multiple receivers)
        # ----------------------------------------------------
        out_edges = []
        for u, v, key, data in graph.out_edges(node, keys=True, data=True):
            ts = data.get("timestamp")
            if not isinstance(ts, datetime):
                try:
                    ts = datetime.fromisoformat(str(ts))
                except Exception:
                    continue
            out_edges.append((ts, v, key))

        if out_edges:
            out_edges.sort(key=lambda x: x[0])
            max_fan_out_txs = []
            max_fan_out_recipients = set()

            n = len(out_edges)
            for i in range(n):
                window_start = out_edges[i][0]
                window_end = window_start + timedelta(hours=window_hours)
                
                # Gather unique recipients in this time window
                current_window = []
                unique_recipients = set()
                
                j = i
                while j < n and out_edges[j][0] <= window_end:
                    current_window.append(out_edges[j])
                    unique_recipients.add(out_edges[j][1])
                    j += 1
                
                # Update if this window exceeds the threshold and has more unique targets
                if len(unique_recipients) > degree_threshold and len(unique_recipients) > len(max_fan_out_recipients):
                    max_fan_out_txs = current_window
                    max_fan_out_recipients = unique_recipients

            if max_fan_out_recipients:
                tx_hashes = [item[2] for item in max_fan_out_txs]
                involved = list({node} | max_fan_out_recipients)
                recip_count = len(max_fan_out_recipients)

                # Severity: base 50, +2 points for each recipient exceeding the threshold (capped at 100)
                severity = int(min(100, 50 + (recip_count - degree_threshold) * 2))
                
                desc = (
                    f"Wallet {node} executed a rapid fan-out (splitting funds) to {recip_count} "
                    f"unique recipients (threshold is {degree_threshold}) within a {window_hours} "
                    f"hour window, consistent with layer-splitting laundering behavior."
                )

                flagged.append({
                    "pattern_type": "fan_out_in",
                    "involved_addresses": involved,
                    "severity": severity,
                    "description": desc,
                    "evidence": {
                        "tx_hashes": tx_hashes,
                        "details": {
                            "type": "fan_out",
                            "origin_wallet": node,
                            "degree_count": recip_count,
                            "degree_threshold": degree_threshold,
                            "window_hours": window_hours,
                            "recipients": list(max_fan_out_recipients)
                        }
                    }
                })

        # ----------------------------------------------------
        # 2. FAN-IN (Rapid consolidation from multiple senders)
        # ----------------------------------------------------
        in_edges = []
        for u, v, key, data in graph.in_edges(node, keys=True, data=True):
            ts = data.get("timestamp")
            if not isinstance(ts, datetime):
                try:
                    ts = datetime.fromisoformat(str(ts))
                except Exception:
                    continue
            in_edges.append((ts, u, key))

        if in_edges:
            in_edges.sort(key=lambda x: x[0])
            max_fan_in_txs = []
            max_fan_in_senders = set()

            n = len(in_edges)
            for i in range(n):
                window_start = in_edges[i][0]
                window_end = window_start + timedelta(hours=window_hours)
                
                # Gather unique senders in this time window
                current_window = []
                unique_senders = set()
                
                j = i
                while j < n and in_edges[j][0] <= window_end:
                    current_window.append(in_edges[j])
                    unique_senders.add(in_edges[j][1])
                    j += 1
                
                # Update if this window exceeds the threshold and has more unique senders
                if len(unique_senders) > degree_threshold and len(unique_senders) > len(max_fan_in_senders):
                    max_fan_in_txs = current_window
                    max_fan_in_senders = unique_senders

            if max_fan_in_senders:
                tx_hashes = [item[2] for item in max_fan_in_txs]
                involved = list({node} | max_fan_in_senders)
                senders_count = len(max_fan_in_senders)

                severity = int(min(100, 50 + (senders_count - degree_threshold) * 2))
                
                desc = (
                    f"Wallet {node} executed a rapid fan-in (consolidating funds) from {senders_count} "
                    f"unique senders (threshold is {degree_threshold}) within a {window_hours} "
                    f"hour window, consistent with layered consolidation laundering behavior."
                )

                flagged.append({
                    "pattern_type": "fan_out_in",
                    "involved_addresses": involved,
                    "severity": severity,
                    "description": desc,
                    "evidence": {
                        "tx_hashes": tx_hashes,
                        "details": {
                            "type": "fan_in",
                            "destination_wallet": node,
                            "degree_count": senders_count,
                            "degree_threshold": degree_threshold,
                            "window_hours": window_hours,
                            "senders": list(max_fan_in_senders)
                        }
                    }
                })

    return flagged
