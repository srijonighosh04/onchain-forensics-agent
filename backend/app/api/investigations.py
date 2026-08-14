import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status, BackgroundTasks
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


def run_async_investigation(investigation_id: uuid.UUID, address: str, depth: int, max_nodes: int):
    """Background worker to construct transaction network, analyze risk patterns, and compile report."""
    from app.core.db import SessionLocal
    db = SessionLocal()

    investigation = db.query(Investigation).filter(Investigation.id == investigation_id).first()
    if not investigation:
        logger.error("Background task error: Investigation not found in DB", investigation_id=str(investigation_id))
        db.close()
        return

    investigation.status = InvestigationStatus.RUNNING
    db.commit()

    try:
        from app.services.etherscan_client import EtherscanClient, EtherscanRateLimitError, EtherscanInvalidAddressError, EtherscanAPIError
        
        # 1. Sync seed address directly first to catch specific API errors
        client = EtherscanClient(db)
        client.sync_wallet(address)

        # 2. Build graph using BFS
        graph = build_wallet_graph(
            db=db,
            seed_address=address,
            depth=depth,
            max_nodes=max_nodes
        )

        # 3. Check for empty transaction history
        if graph.number_of_edges() == 0:
            raise ValueError("No transaction history found for this address.")

        all_nodes = list(graph.nodes)

        # 4. Execute all 5 detectors
        p_structuring = detect_structuring(graph)
        p_peel_chain = detect_peel_chain(graph)
        p_fan_out_in = detect_fan_out_in(graph)
        p_mixer_contact = detect_mixer_contact(graph)
        p_velocity = detect_high_velocity(graph)

        combined_patterns = p_structuring + p_peel_chain + p_fan_out_in + p_mixer_contact + p_velocity

        # 5. Aggregate risk scoring
        results = combine_and_score(combined_patterns, all_nodes)

        # Find the aggregate risk score for the seed address
        seed_risk_score = 0
        for item in results["wallets"]:
            if item["address"] == address:
                seed_risk_score = item["risk_score"]
                break

        # Save wallet scores and flagged patterns count to report_json
        report_data = {
            "wallets": results["wallets"],
            "flagged_patterns_count": len(results["flagged_patterns"])
        }

        investigation.risk_score = seed_risk_score
        investigation.report_json = report_data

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

        # 6. Generate AI Forensic Compliance Report using agent
        agent = InvestigationAgent(db, investigation_id)
        agent.generate_report()

        logger.info(
            "Forensic background investigation pipeline completed successfully",
            investigation_id=str(investigation_id),
            seed_address=address,
            risk_score=seed_risk_score,
            patterns=len(results["flagged_patterns"])
        )

    except EtherscanRateLimitError as e:
        db.rollback()
        logger.error("Background investigation failed (Rate Limit)", seed_address=address, error=str(e))
        investigation.status = InvestigationStatus.FAILED
        investigation.report_json = {
            "error": "Etherscan API rate limit reached. Please retry in a few seconds.",
            "error_type": "RATE_LIMIT"
        }
        db.commit()

    except EtherscanInvalidAddressError as e:
        db.rollback()
        logger.error("Background investigation failed (Invalid Address)", seed_address=address, error=str(e))
        investigation.status = InvestigationStatus.FAILED
        investigation.report_json = {
            "error": "The address format is invalid or not recognized by Etherscan.",
            "error_type": "INVALID_ADDRESS"
        }
        db.commit()

    except EtherscanAPIError as e:
        db.rollback()
        logger.error("Background investigation failed (API Error)", seed_address=address, error=str(e))
        investigation.status = InvestigationStatus.FAILED
        investigation.report_json = {
            "error": f"Etherscan upstream API failure: {str(e)}",
            "error_type": "API_FAILURE"
        }
        db.commit()

    except ValueError as e:
        db.rollback()
        logger.error("Background investigation failed (No Transaction History)", seed_address=address, error=str(e))
        investigation.status = InvestigationStatus.FAILED
        investigation.report_json = {
            "error": str(e),
            "error_type": "NO_TX_HISTORY"
        }
        db.commit()

    except Exception as e:
        db.rollback()
        logger.error("Background investigation failed (Unhandled Error)", seed_address=address, error=str(e))
        investigation.status = InvestigationStatus.FAILED
        investigation.report_json = {
            "error": f"Internal agent reasoning/network pipeline error: {str(e)}",
            "error_type": "UNKNOWN"
        }
        db.commit()

    finally:
        db.close()


@router.post("", response_model=InvestigationCreateResponseSchema, status_code=status.HTTP_201_CREATED)
def create_investigation(
    payload: InvestigationRequestSchema,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Creates a new autonomous forensic investigation by enqueuing a background pipeline task."""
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
        # Create investigation record in PENDING state
        investigation = Investigation(
            seed_address=address_lower,
            status=InvestigationStatus.PENDING,
            risk_score=None,
            report_json=None
        )
        db.add(investigation)
        db.commit()

        # Enqueue background task
        background_tasks.add_task(
            run_async_investigation,
            investigation.id,
            address_lower,
            depth,
            max_nodes
        )

        logger.info("Forensic investigation task enqueued", investigation_id=str(investigation.id), seed_address=address_lower)
        return InvestigationCreateResponseSchema(investigation_id=str(investigation.id))

    except Exception as e:
        db.rollback()
        logger.error("Forensic investigation creation failed", seed_address=address_lower, error=str(e))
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
    report_json_data = dict(investigation.report_json) if investigation.report_json else {}

    if payload.conversation_history is not None and len(payload.conversation_history) > 0:
        history = [msg.model_dump() for msg in payload.conversation_history]
    else:
        history = report_json_data.get("chat_history", [])

    try:
        agent = InvestigationChatAgent(db, investigation_uuid)
        response, updated_history = agent.chat(payload.message, history)
        
        # Update database state and commit
        report_json_data["chat_history"] = updated_history
        investigation.report_json = report_json_data
        db.commit()

        # Sync in-memory session cache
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


class InvestigationResponseSchema(BaseModel):
    id: str
    seed_address: str
    status: str
    risk_score: Optional[float] = None
    report_json: Optional[Any] = None
    created_at: str

@router.get("", response_model=list[InvestigationResponseSchema])
def list_investigations(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """List past forensic investigations sorted by creation date descending."""
    investigations = db.query(Investigation).order_by(Investigation.created_at.desc()).limit(limit).all()
    
    response = []
    for inv in investigations:
        report_json_data = dict(inv.report_json) if inv.report_json else {}
        clean_report_json = {
            "wallets_count": len(report_json_data.get("wallets", [])),
            "flagged_patterns_count": report_json_data.get("flagged_patterns_count", 0),
            "error": report_json_data.get("error"),
            "error_type": report_json_data.get("error_type")
        }
        
        response.append(
            InvestigationResponseSchema(
                id=str(inv.id),
                seed_address=inv.seed_address,
                status=inv.status.value if hasattr(inv.status, "value") else str(inv.status),
                risk_score=inv.risk_score,
                report_json=clean_report_json,
                created_at=inv.created_at.isoformat() if inv.created_at else ""
            )
        )
    return response

@router.get("/{id}", response_model=InvestigationResponseSchema)
def get_investigation(id: str, db: Session = Depends(get_db)):
    """Fetch the status and results of a forensic investigation."""
    try:
        investigation_uuid = uuid.UUID(id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid UUID format for investigation ID."
        )

    investigation = db.query(Investigation).filter(Investigation.id == investigation_uuid).first()
    if not investigation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation with ID {id} not found."
        )

    # Dynamically inject flagged patterns from the database
    patterns = db.query(FlaggedPattern).filter(FlaggedPattern.investigation_id == investigation.id).all()
    patterns_serialized = [
        {
            "id": p.id,
            "pattern_type": p.pattern_type.value if hasattr(p.pattern_type, "value") else str(p.pattern_type),
            "involved_addresses": p.involved_addresses,
            "severity": p.severity,
            "description": p.description
        }
        for p in patterns
    ]

    report_json_data = dict(investigation.report_json) if investigation.report_json else {}
    report_json_data["flagged_patterns"] = patterns_serialized

    return InvestigationResponseSchema(
        id=str(investigation.id),
        seed_address=investigation.seed_address,
        status=investigation.status.value if hasattr(investigation.status, "value") else str(investigation.status),
        risk_score=investigation.risk_score,
        report_json=report_json_data,
        created_at=investigation.created_at.isoformat() if investigation.created_at else ""
    )

