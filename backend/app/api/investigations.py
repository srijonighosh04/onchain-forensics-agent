import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional, Any
import structlog

from app.core.db import get_db
from app.agents.investigation_agent import InvestigationAgent, InvestigationReportSchema
from app.agents.investigation_chat import InvestigationChatAgent, ChatRequestSchema, ChatResponseSchema, ChatMessage
from app.models.investigation import Investigation, InvestigationStatus
from app.models.flagged_pattern import FlaggedPattern
from app.services.graph_builder import build_wallet_graph, graph_summary, graph_to_json
from app.services.detectors import (
    detect_structuring,
    detect_peel_chain,
    detect_fan_out_in,
    detect_mixer_contact,
    detect_high_velocity,
    combine_and_score
)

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

class InvestigationRequestSchema(BaseModel):
    address: str
    depth: Optional[int] = 2
    max_nodes: Optional[int] = 200

class InvestigationCreateResponseSchema(BaseModel):
    investigation_id: str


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


@router.post("", response_model=InvestigationCreateResponseSchema, status_code=status.HTTP_201_CREATED)
def create_investigation(
    payload: InvestigationRequestSchema,
    db: Session = Depends(get_db)
):
    """Creates a new autonomous forensic investigation.
    
    1. Crawls Etherscan to build the transaction network graph.
    2. Runs 5 transaction pattern detectors (structuring, peel chain, fan-out/in, mixer contact, velocity).
    3. Calculates ranked aggregate risk scores for all wallets.
    4. Saves the investigation and flagged pattern events into Postgres.
    """
    address = payload.address
    depth = payload.depth or 2
    max_nodes = payload.max_nodes or 200

    # EVM address format check
    if not address.startswith("0x") or len(address) != 42:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid EVM address format. Must start with '0x' and be 42 characters long."
        )

    address_lower = address.lower().strip()
    logger.info("Initializing forensic investigation", seed_address=address_lower, depth=depth, max_nodes=max_nodes)

    try:
        # 1. Build graph
        graph = build_wallet_graph(
            db=db,
            seed_address=address_lower,
            depth=depth,
            max_nodes=max_nodes
        )

        all_nodes = list(graph.nodes)

        # 2. Execute all 5 detectors
        p_structuring = detect_structuring(graph)
        p_peel_chain = detect_peel_chain(graph)
        p_fan_out_in = detect_fan_out_in(graph)
        p_mixer_contact = detect_mixer_contact(graph)
        p_velocity = detect_high_velocity(graph)

        combined_patterns = p_structuring + p_peel_chain + p_fan_out_in + p_mixer_contact + p_velocity

        # 3. Aggregate risk scoring
        results = combine_and_score(combined_patterns, all_nodes)

        # Find the aggregate risk score for the seed address
        seed_risk_score = 0
        for item in results["wallets"]:
            if item["address"] == address_lower:
                seed_risk_score = item["risk_score"]
                break

        # 4. Save to Database
        # Convert Pydantic-compatible report details into a native dictionary
        report_data = {
            "wallets": results["wallets"],
            "flagged_patterns_count": len(results["flagged_patterns"])
        }

        # Create investigation record
        investigation = Investigation(
            seed_address=address_lower,
            status=InvestigationStatus.COMPLETE,
            risk_score=seed_risk_score,
            report_json=report_data
        )
        db.add(investigation)
        db.flush()  # Retrieve generated UUID

        # Insert flagged patterns linked to this investigation
        for p in results["flagged_patterns"]:
            flagged_pat = FlaggedPattern(
                investigation_id=investigation.id,
                pattern_type=p["pattern_type"],
                involved_addresses=p["involved_addresses"],
                severity=p["severity"],
                description=p["description"]
            )
            db.add(flagged_pat)

        db.commit()

        logger.info(
            "Forensic investigation successfully completed and saved",
            investigation_id=str(investigation.id),
            seed_address=address_lower,
            seed_risk_score=seed_risk_score,
            flagged_patterns_count=len(results["flagged_patterns"])
        )

        return InvestigationCreateResponseSchema(investigation_id=str(investigation.id))

    except Exception as e:
        db.rollback()
        logger.error("Forensic investigation failed", seed_address=address_lower, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute forensic investigation: {str(e)}"
        )


@router.post("/{id}/generate-report", response_model=InvestigationReportSchema)
def generate_investigation_report(id: str, db: Session = Depends(get_db)):
    """Runs the AI forensic investigator agent to analyze the transaction graph and patterns."""
    try:
        investigation_uuid = uuid.UUID(id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid UUID format for investigation ID."
        )

    try:
        agent = InvestigationAgent(db, investigation_uuid)
        report = agent.generate_report()
        return report
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error("AI report generation failed", id=id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate investigation report: {str(e)}"
        )


# Global in-memory chat session cache mapping investigation_id (UUID string) -> list of message dicts
conversation_sessions: dict[str, list[dict[str, str]]] = {}

@router.post("/{id}/chat", response_model=ChatResponseSchema)
def chat_with_investigation(
    id: str,
    payload: ChatRequestSchema,
    db: Session = Depends(get_db)
):
    """Enables follow-up conversation about an investigation, maintaining in-memory session history."""
    try:
        investigation_uuid = uuid.UUID(id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid UUID format for investigation ID."
        )

    # Check if investigation exists
    investigation = db.query(Investigation).filter(Investigation.id == investigation_uuid).first()
    if not investigation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation with ID {id} not found."
        )

    session_key = str(investigation_uuid)
    if payload.conversation_history is not None:
        history = [msg.model_dump() for msg in payload.conversation_history]
    else:
        history = conversation_sessions.get(session_key, [])

    try:
        agent = InvestigationChatAgent(db, investigation_uuid)
        response, updated_history = agent.chat(payload.message, history)
        
        # Update in-memory state
        conversation_sessions[session_key] = updated_history
        
        return ChatResponseSchema(
            response=response,
            conversation_history=[ChatMessage(**msg) for msg in updated_history]
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error("Chat agent execution failed", id=id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute chat conversation: {str(e)}"
        )
