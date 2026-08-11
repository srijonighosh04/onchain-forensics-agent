import networkx as nx
import structlog
from datetime import datetime
from typing import Any, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.wallet import Wallet, EntityType
from app.models.transaction import Transaction
from app.services.etherscan_client import EtherscanClient

logger = structlog.get_logger()

def build_wallet_graph(db: Session, seed_address: str, depth: int = 2, max_nodes: int = 200) -> nx.MultiDiGraph:
    """Builds a directed transaction network graph using Breadth-First Search (BFS).
    
    Crawls from a seed address, syncs missing transaction histories via EtherscanClient,
    and returns a networkx MultiDiGraph showing wallet-to-wallet flows.
    """
    seed_lower = seed_address.lower().strip()
    graph = nx.MultiDiGraph()
    client = EtherscanClient(db)

    # Queue for BFS traversal: list of (address, current_depth)
    queue = [(seed_lower, 0)]
    expanded = set()

    # Create target seed node in the graph
    seed_wallet = db.query(Wallet).filter(Wallet.address == seed_lower).first()
    seed_label = seed_wallet.label if seed_wallet else None
    seed_type = seed_wallet.entity_type if seed_wallet else None
    graph.add_node(seed_lower, label=seed_label, entity_type=seed_type)

    while queue:
        # Check node limits before expanding
        if graph.number_of_nodes() >= max_nodes:
            logger.info(
                "Graph node expansion cutoff reached", 
                max_nodes=max_nodes, 
                current_nodes=graph.number_of_nodes()
            )
            break

        addr, current_depth = queue.pop(0)

        # Halt further depth expansion
        if current_depth >= depth:
            continue

        if addr in expanded:
            continue

        expanded.add(addr)

        # Sync this address using the Etherscan Client (database cache handles it)
        try:
            client.sync_wallet(addr)
        except Exception as e:
            logger.warning(
                "Error syncing wallet during graph BFS crawl, proceeding with cached database records", 
                address=addr, 
                error=str(e)
            )

        # Query all transactions involving the address in our local database
        txs = db.query(Transaction).filter(
            (Transaction.from_address == addr) | (Transaction.to_address == addr)
        ).all()

        for tx in txs:
            from_addr = tx.from_address
            to_addr = tx.to_address

            # Check node limits before inserting new nodes
            potential_nodes = 0
            if not graph.has_node(from_addr):
                potential_nodes += 1
            if not graph.has_node(to_addr):
                potential_nodes += 1

            if graph.number_of_nodes() + potential_nodes > max_nodes:
                continue

            # Upsert nodes in the graph
            for node_addr in (from_addr, to_addr):
                if not graph.has_node(node_addr):
                    wallet = db.query(Wallet).filter(Wallet.address == node_addr).first()
                    label = wallet.label if wallet else None
                    entity_type = wallet.entity_type if wallet else None
                    
                    graph.add_node(node_addr, label=label, entity_type=entity_type)
                    
                    # Queue new node for the next depth hop
                    if current_depth + 1 < depth and node_addr not in expanded:
                        queue.append((node_addr, current_depth + 1))

            # Add directed edge using transaction hash as key
            graph.add_edge(
                from_addr,
                to_addr,
                key=tx.hash,
                value=tx.value,
                timestamp=tx.timestamp,
                token=tx.token
            )

    return graph

def graph_summary(graph: nx.MultiDiGraph) -> dict[str, Any]:
    """Computes high-level network topology metrics and known address matches."""
    node_count = graph.number_of_nodes()
    edge_count = graph.number_of_edges()

    # Calculate total volume of native ETH transfers
    total_eth_volume_wei = 0
    for _, _, data in graph.edges(data=True):
        if data.get("token") is None:
            try:
                total_eth_volume_wei += int(data.get("value", 0))
            except ValueError:
                pass
    
    total_eth_volume = total_eth_volume_wei / 1e18  # Convert wei to ETH

    # Top 5 in-degree and out-degree nodes
    top_in_degree = sorted(graph.in_degree(), key=lambda x: x[1], reverse=True)[:5]
    top_out_degree = sorted(graph.out_degree(), key=lambda x: x[1], reverse=True)[:5]

    # Match known entities in the graph (exchanges, mixers, sanctioned)
    known_entities = []
    for node, attrs in graph.nodes(data=True):
        label = attrs.get("label")
        entity_type = attrs.get("entity_type")
        # A wallet is "known" if it has a custom label OR its type is not UNKNOWN
        if label or (entity_type and entity_type != EntityType.UNKNOWN):
            known_entities.append({
                "address": node,
                "label": label,
                "entity_type": entity_type.value if hasattr(entity_type, "value") else str(entity_type) if entity_type else None
            })

    return {
        "node_count": node_count,
        "edge_count": edge_count,
        "total_eth_volume": total_eth_volume,
        "top_in_degree": [{"address": node, "count": deg} for node, deg in top_in_degree],
        "top_out_degree": [{"address": node, "count": deg} for node, deg in top_out_degree],
        "known_entities": known_entities
    }

def graph_to_json(graph: nx.MultiDiGraph) -> dict[str, Any]:
    """Serializes the graph into a standard JSON schema, calculating custom risk scores."""
    serialized_nodes = []
    serialized_edges = []

    # Cache helper to compute risk-scoring heuristics
    # Checks if a node is directly connected to a sanctioned or mixer node in the graph
    for node, attrs in graph.nodes(data=True):
        entity_type = attrs.get("entity_type")
        label = attrs.get("label")

        # 1. Base entity risk scores
        if entity_type == EntityType.SANCTIONED:
            risk_score = 100
        elif entity_type == EntityType.MIXER:
            risk_score = 80
        elif entity_type == EntityType.EXCHANGE:
            risk_score = 15
        else:
            # 2. Check 1-hop connections for risk propagation (both directions)
            direct_sanctioned_connection = False
            direct_mixer_connection = False
            
            # Outgoing neighbors
            for neighbor in graph.successors(node) if hasattr(graph, "successors") else graph.neighbors(node):
                n_type = graph.nodes[neighbor].get("entity_type")
                if n_type == EntityType.SANCTIONED:
                    direct_sanctioned_connection = True
                if n_type == EntityType.MIXER:
                    direct_mixer_connection = True

            # Incoming predecessors
            for predecessor in graph.predecessors(node) if hasattr(graph, "predecessors") else []:
                p_type = graph.nodes[predecessor].get("entity_type")
                if p_type == EntityType.SANCTIONED:
                    direct_sanctioned_connection = True
                if p_type == EntityType.MIXER:
                    direct_mixer_connection = True

            if direct_sanctioned_connection:
                risk_score = 50
            elif direct_mixer_connection:
                risk_score = 35
            else:
                risk_score = 0

        serialized_nodes.append({
            "id": node,
            "label": label,
            "entity_type": entity_type.value if hasattr(entity_type, "value") else str(entity_type) if entity_type else None,
            "risk_score": risk_score
        })

    # Serialise multi-directed edges
    for u, v, key, data in graph.edges(keys=True, data=True):
        ts = data.get("timestamp")
        ts_str = ts.isoformat() if isinstance(ts, datetime) else str(ts) if ts else None
        
        serialized_edges.append({
            "source": u,
            "target": v,
            "tx_hash": key,
            "value": data.get("value"),
            "timestamp": ts_str,
            "token": data.get("token")
        })

    return {
        "nodes": serialized_nodes,
        "edges": serialized_edges
    }
