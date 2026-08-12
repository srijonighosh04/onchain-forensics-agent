from typing import Any

from app.services.detectors.structuring import detect_structuring
from app.services.detectors.peel_chain import detect_peel_chain
from app.services.detectors.fan_out_in import detect_fan_out_in
from app.services.detectors.mixer_contact import detect_mixer_contact
from app.services.detectors.high_velocity import detect_high_velocity

__all__ = [
    "detect_structuring",
    "detect_peel_chain",
    "detect_fan_out_in",
    "detect_mixer_contact",
    "detect_high_velocity",
    "combine_and_score"
]

def combine_and_score(all_flagged_patterns: list[dict[str, Any]], all_nodes: list[str]) -> dict[str, Any]:
    """Deduplicates overlapping flagged patterns and computes aggregate risk scores for each wallet in the graph.
    
    Returns:
        A dictionary with two keys:
        - "wallets": A list of dicts {"address": str, "risk_score": int} sorted in descending order of risk_score.
        - "flagged_patterns": A globally deduplicated list of flagged patterns.
    """
    # 1. Globally deduplicate the flagged patterns
    # If the same pattern affects the exact same set of addresses, we only keep the one with the highest severity.
    dedup_global = []
    seen_patterns = {}

    for p in all_flagged_patterns:
        # Generate a unique key based on type and sorted addresses
        key = (p["pattern_type"], tuple(sorted(p["involved_addresses"])))
        if key not in seen_patterns:
            seen_patterns[key] = len(dedup_global)
            dedup_global.append(p)
        else:
            idx = seen_patterns[key]
            # Keep the highest severity pattern
            if p["severity"] > dedup_global[idx]["severity"]:
                dedup_global[idx] = p

    # 2. Compute aggregate risk score per wallet address
    # INTERVIEW EXPLAINABLE AGGREGATE RISK FORMULA WEIGHTING LOGIC:
    # - Risk score = S_max + (100 - S_max) * (0.25 * S_second / 100 + 0.1 * sum(S_others) / 100)
    # - Rationale: The most severe flag (S_max) sets the base risk floor (e.g. sanctioned contact instantly sets it to 100).
    # - Additional indicators increase the score to reflect compounding risk, but with diminishing returns (using the remaining headroom `100 - S_max` as a multiplier).
    # - This prevents "risk dilution" (where multiple low-severity alerts pull down a high-severity alert in a simple average) and caps the aggregate score at 100.
    wallet_risk_scores = []

    for addr in all_nodes:
        addr_lower = addr.lower().strip()
        
        # Collect all unique, highest-severity patterns involving this address
        addr_patterns = {}
        for p in dedup_global:
            if addr_lower in [val.lower().strip() for val in p["involved_addresses"]]:
                p_type = p["pattern_type"]
                # Keep only the highest severity for this pattern type on this wallet
                if p_type not in addr_patterns or p["severity"] > addr_patterns[p_type]:
                    addr_patterns[p_type] = p["severity"]

        severities = sorted(list(addr_patterns.values()), reverse=True)

        if not severities:
            risk_score = 0
        else:
            s_max = severities[0]
            s_second = severities[1] if len(severities) > 1 else 0.0
            s_others = sum(severities[2:]) if len(severities) > 2 else 0.0

            # Core aggregation formula
            score = s_max + (100.0 - s_max) * (0.25 * s_second / 100.0 + 0.1 * s_others / 100.0)
            risk_score = int(min(100.0, score) + 0.5)

        wallet_risk_scores.append({
            "address": addr_lower,
            "risk_score": risk_score
        })

    # Sort wallets by risk score descending
    wallet_risk_scores.sort(key=lambda x: x["risk_score"], reverse=True)

    return {
        "wallets": wallet_risk_scores,
        "flagged_patterns": dedup_global
    }
