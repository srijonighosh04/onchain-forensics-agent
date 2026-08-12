import networkx as nx
from datetime import datetime, timedelta
from typing import Any

def detect_structuring(graph: nx.MultiDiGraph, threshold: float = 10000.0, window_hours: float = 24.0) -> list[dict[str, Any]]:
    """Identifies potential structuring patterns: sending multiple transactions just under a threshold.
    
    Scans for wallets that send 3 or more transactions within a sliding time window where 
    each transaction's value is between 90% and 100% of the specified threshold.
    """
    flagged = []

    for sender in graph.nodes:
        # 1. Gather candidates: outgoing transactions within 10% below the threshold
        candidates = []
        for u, v, key, data in graph.out_edges(sender, keys=True, data=True):
            try:
                # Convert Wei value (stored as string) to standard units (ether/tokens)
                raw_val = float(data.get("value", 0))
                val = raw_val / 1e18
            except (ValueError, TypeError):
                continue

            ts = data.get("timestamp")
            if not isinstance(ts, datetime):
                # Try to parse timestamp from ISO string format if not a datetime object
                try:
                    ts = datetime.fromisoformat(str(ts))
                except Exception:
                    continue

            # Target structuring range: [90% of threshold, 100% of threshold]
            if 0.9 * threshold <= val <= threshold:
                candidates.append({
                    "tx_hash": key,
                    "to": v,
                    "value": val,
                    "timestamp": ts
                })

        # Need at least 3 candidates to perform a structuring check
        if len(candidates) < 3:
            continue

        # Sort candidate transactions chronologically
        candidates.sort(key=lambda x: x["timestamp"])

        # 2. Sliding time-window search
        i = 0
        n = len(candidates)
        while i < n:
            window_start = candidates[i]["timestamp"]
            window_end = window_start + timedelta(hours=window_hours)

            # Collect all candidates falling within this window
            window_txs = []
            j = i
            while j < n and candidates[j]["timestamp"] <= window_end:
                window_txs.append(candidates[j])
                j += 1

            if len(window_txs) >= 3:
                # We found a structuring pattern!
                tx_hashes = [tx["tx_hash"] for tx in window_txs]
                recipients = list({tx["to"] for tx in window_txs})
                involved_addresses = list({sender} | set(recipients))

                # Calculate metrics for severity scaling
                count = len(window_txs)
                vals = [tx["value"] for tx in window_txs]
                avg_val = sum(vals) / count
                total_val = sum(vals)

                # Base severity for 3 transactions is 50.
                # Increase severity by +10 for each additional transaction, capped at +30.
                tx_bonus = min(30, (count - 3) * 10)

                # Scale up to +20 points based on how close the average transaction value is to the threshold.
                # 90% threshold = 0 points; 100% threshold = 20 points.
                closeness_ratio = avg_val / threshold
                closeness_bonus = max(0.0, min(20.0, (closeness_ratio - 0.9) / 0.1 * 20.0))

                severity = int(round(min(100.0, 50.0 + tx_bonus + closeness_bonus)))

                # Compile LLM-readable factual description
                desc = (
                    f"Wallet {sender} sent {count} transactions valued between {min(vals):,.2f} and {max(vals):,.2f} "
                    f"units (threshold is {threshold:,.2f}) to {len(recipients)} recipient(s) within a "
                    f"{window_hours} hour window, consistent with structuring to avoid reporting bounds."
                )

                flagged.append({
                    "pattern_type": "structuring",
                    "involved_addresses": involved_addresses,
                    "severity": severity,
                    "description": desc,
                    "evidence": {
                        "tx_hashes": tx_hashes,
                        "details": {
                            "sender": sender,
                            "transactions_count": count,
                            "window_hours": window_hours,
                            "threshold": threshold,
                            "min_value": min(vals),
                            "max_value": max(vals),
                            "average_value": avg_val,
                            "total_value": total_val,
                            "recipients": recipients
                        }
                    }
                })

                # Skip index past current window to prevent overlapping/duplicate flags
                i = j
            else:
                i += 1

    return flagged
