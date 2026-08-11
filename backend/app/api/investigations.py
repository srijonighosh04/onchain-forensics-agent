from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional, Any
import structlog

from app.core.db import get_db
from app.services.graph_builder import build_wallet_graph, graph_summary, graph_to_json

logger = structlog.get_logger()
router = APIRouter(prefix="/api/investigations", tags=["Investigations"])

class GraphNodeSchema(BaseModel):
    id: str
    label: Optional[str] = None
    entity_type: Optional[str] = None
    risk_score: int

class GraphEdgeSchema(BaseModel):
    source: str
    target: str
    tx_hash: str
    value: str
    timestamp: Optional[str] = None
    token: Optional[str] = None

class GraphResponseSchema(BaseModel):
    nodes: list[GraphNodeSchema]
    edges: list[GraphEdgeSchema]

@router.get("/{address}/graph", response_model=GraphResponseSchema)
def get_wallet_graph(
    address: str, 
    depth: int = Query(default=2, ge=1, le=4),
    max_nodes: int = Query(default=200, ge=10, le=1000),
    db: Session = Depends(get_db)
):
    """Generates a directed transaction flow graph originating from a target seed address."""
    # EVM address format check
    if not address.startswith("0x") or len(address) != 42:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid EVM address format. Must start with '0x' and be 42 characters long."
        )

    try:
        # Build network graph using BFS traversal
        graph = build_wallet_graph(
            db=db, 
            seed_address=address, 
            depth=depth, 
            max_nodes=max_nodes
        )
        
        # Calculate summary metrics and output to logs
        summary = graph_summary(graph)
        logger.info(
            "Graph construction summary compiled",
            seed_address=address,
            depth=depth,
            nodes=summary["node_count"],
            edges=summary["edge_count"],
            volume_eth=summary["total_eth_volume"],
            known_entities_count=len(summary["known_entities"])
        )
        
        # Serialize and return
        return graph_to_json(graph)
        
    except Exception as e:
        logger.error("Graph construction failed", address=address, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate transaction graph: {str(e)}"
        )
