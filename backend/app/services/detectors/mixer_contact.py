import networkx as nx
from typing import Any

from app.models.wallet import EntityType

def detect_mixer_contact(graph: nx.MultiDiGraph, known_entities: Any = None) -> list[dict[str, Any]]:
    """Flags wallets within 2 hops of a mixer or sanctioned entity.
    
    Proximity distance checks are performed on the undirected representation of the graph.
    """
    flagged = []
    
    # 1. Identify all threat nodes in the graph (Mixers or Sanctioned wallets)
    threat_nodes = []
    for node, attrs in graph.nodes(data=True):
        ent_type = attrs.get("entity_type")
        if ent_type in (EntityType.MIXER, EntityType.SANCTIONED):
            threat_nodes.append((node, ent_type))

    if not threat_nodes:
        return []

    # Convert the MultiDiGraph to an undirected graph to find connection distances in both directions
    undirected = graph.to_undirected()

    # 2. Check connections of all other nodes to the threat nodes
    for node, attrs in graph.nodes(data=True):
        ent_type = attrs.get("entity_type")
        
        # Skip the threat nodes themselves
        if ent_type in (EntityType.MIXER, EntityType.SANCTIONED):
            continue

        best_flag = None

        for threat_addr, threat_type in threat_nodes:
            # Check if there is a path
            if nx.has_path(undirected, node, threat_addr):
                dist = nx.shortest_path_length(undirected, source=node, target=threat_addr)
                
                # Check within 2 hops (direct or 1 intermediary hop)
                if dist in (1, 2):
                    # Severity calculation
                    if threat_type == EntityType.SANCTIONED:
                        severity = 100 if dist == 1 else 70
                        threat_label = "Sanctioned Entity"
                    else:  # EntityType.MIXER
                        severity = 70 if dist == 1 else 40
                        threat_label = "Mixing Pool"

                    # Formulate severity flag details
                    flag_candidate = {
                        "severity": severity,
                        "threat_addr": threat_addr,
                        "threat_type": threat_type,
                        "threat_label": threat_label,
                        "distance": dist
                    }

                    # We want to keep the flag with the highest severity if multiple threats exist
                    if best_flag is None or severity > best_flag["severity"]:
                        best_flag = flag_candidate

        if best_flag:
            threat_addr = best_flag["threat_addr"]
            threat_label = best_flag["threat_label"]
            dist = best_flag["distance"]
            severity = best_flag["severity"]

            # Factual LLM-evidence description
            hop_desc = "direct transaction history" if dist == 1 else "indirect connection (2 hops away)"
            desc = (
                f"Wallet {node} has a {hop_desc} with known {threat_label} {threat_addr}, "
                f"indicating exposure to potential money-laundering or sanctioned assets."
            )

            # Find transaction hashes linking them (for evidence tx_hashes list)
            tx_hashes = []
            if dist == 1:
                # Direct links (either directed edge from node to threat_addr or vice-versa)
                for u, v, key in graph.edges(keys=True):
                    if (u == node and v == threat_addr) or (u == threat_addr and v == node):
                        tx_hashes.append(key)
            else:
                # 2-hop links (find the paths of length 2 and extract all intermediate edge keys)
                # NetworkX shortest_path returns the sequence of nodes: [node, intermediary, threat_addr]
                try:
                    path_nodes = nx.shortest_path(undirected, source=node, target=threat_addr)
                    if len(path_nodes) == 3:
                        n1, n2, n3 = path_nodes
                        # Get edge keys for (n1, n2) and (n2, n3)
                        for u, v, key in graph.edges(keys=True):
                            if (u == n1 and v == n2) or (u == n2 and v == n1) or (u == n2 and v == n3) or (u == n3 and v == n2):
                                if key not in tx_hashes:
                                    tx_hashes.append(key)
                except Exception:
                    pass

            flagged.append({
                "pattern_type": "mixer_contact",
                "involved_addresses": [node, threat_addr],
                "severity": severity,
                "description": desc,
                "evidence": {
                    "tx_hashes": tx_hashes,
                    "details": {
                        "origin_wallet": node,
                        "contact_wallet": threat_addr,
                        "contact_type": best_flag["threat_type"].value if hasattr(best_flag["threat_type"], "value") else str(best_flag["threat_type"]),
                        "distance_hops": dist
                    }
                }
            })

    return flagged
