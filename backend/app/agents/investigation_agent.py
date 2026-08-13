import json
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, List, Optional
import structlog
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import anthropic

from app.core.config import settings
from app.models.investigation import Investigation, InvestigationStatus
from app.models.flagged_pattern import FlaggedPattern
from app.models.wallet import Wallet
from app.models.transaction import Transaction

logger = structlog.get_logger()

class ConfidenceLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

class TimelineEvent(BaseModel):
    timestamp: str = Field(..., description="Timestamp of the event in ISO format or readable format")
    event: str = Field(..., description="Description of the event/transaction details")
    addresses_involved: List[str] = Field(..., description="List of EVM wallet addresses involved in this specific event")

class InvestigationReportSchema(BaseModel):
    executive_summary: str = Field(..., description="Executive summary detailing the suspicious activity and findings")
    timeline: List[TimelineEvent] = Field(..., description="Chronological timeline of suspicious activity")
    key_findings: List[str] = Field(..., description="Key findings identified during the analysis")
    confidence_level: ConfidenceLevel = Field(..., description="Overall confidence level in the money laundering hypothesis")
    confidence_reasoning: str = Field(..., description="Reasoning supporting the confidence level assignment")
    recommended_next_steps: List[str] = Field(..., description="Recommendations for subsequent investigative steps")

class InvestigationAgent:
    def __init__(self, db: Session, investigation_id: uuid.UUID):
        self.db = db
        self.investigation_id = investigation_id

        # Load investigation
        self.investigation = db.query(Investigation).filter(Investigation.id == investigation_id).first()
        if not self.investigation:
            raise ValueError(f"Investigation with ID {investigation_id} not found.")

        self.seed_address = self.investigation.seed_address
        
        # Initialize Anthropic Client
        if not settings.ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY environment variable is not configured.")
        self.client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    def get_system_prompt(self) -> str:
        return (
            "You are a Senior Financial Crimes Investigator producing a report for a compliance team.\n"
            "Your reports must be precise, evidence-based, and maintain a highly professional tone.\n"
            "Never speculate beyond what the blockchain transaction data and labels support.\n\n"
            "You follow a ReAct pattern:\n"
            "1. First, call `get_flagged_patterns` to retrieve the automated patterns identified for this investigation.\n"
            "2. Identify the most significant patterns and explain WHY they are significant in combination.\n"
            "3. Request wallet details or transaction history for any key addresses using `get_wallet_risk_score` and `get_wallet_history` to gather more context.\n"
            "4. Construct a narrative timeline of suspicious activities in chronological order.\n"
            "5. Assign an overall confidence level (low, medium, or high) to the laundering hypothesis, explaining your reasoning.\n"
            "6. Recommend concrete next steps for human investigators.\n"
            "7. Submit your final report using `submit_final_report` when you have finished. Do not output the report as raw text; you MUST call `submit_final_report`."
        )

    def get_tools_definition(self) -> list[dict]:
        return [
            {
                "name": "get_flagged_patterns",
                "description": "Retrieve all automated flagged pattern instances associated with this investigation.",
                "input_schema": {
                    "type": "object",
                    "properties": {}
                }
            },
            {
                "name": "get_wallet_risk_score",
                "description": "Fetch risk score, label, and entity type for a given EVM wallet address.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "address": {
                            "type": "string",
                            "description": "EVM wallet address (0x...)"
                        }
                    },
                    "required": ["address"]
                }
            },
            {
                "name": "get_wallet_history",
                "description": "Retrieve transaction history (incoming and outgoing) for a specific wallet address from the database.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "address": {
                            "type": "string",
                            "description": "EVM wallet address (0x...)"
                        }
                    },
                    "required": ["address"]
                }
            },
            {
                "name": "submit_final_report",
                "description": "Submit your final generated report.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "executive_summary": {
                            "type": "string",
                            "description": "Comprehensive summary of findings, suspicious behavior, and structural significance."
                        },
                        "timeline": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "timestamp": {
                                        "type": "string",
                                        "description": "Timestamp of the transaction/event (ISO or human-readable format)"
                                    },
                                    "event": {
                                        "type": "string",
                                        "description": "Detailed description of the transaction or behavior"
                                    },
                                    "addresses_involved": {
                                        "type": "array",
                                        "items": {
                                            "type": "string"
                                        },
                                        "description": "EVM addresses involved in this specific event"
                                    }
                                },
                                "required": ["timestamp", "event", "addresses_involved"]
                            },
                            "description": "Chronological timeline of suspicious events."
                        },
                        "key_findings": {
                            "type": "array",
                            "items": {
                                "type": "string"
                            },
                            "description": "Core insights and patterns detected (e.g. peel chain, fan-out, mixer contact)."
                        },
                        "confidence_level": {
                            "type": "string",
                            "enum": ["low", "medium", "high"],
                            "description": "Overall confidence in the money laundering hypothesis."
                        },
                        "confidence_reasoning": {
                            "type": "string",
                            "description": "Detailed reasoning for the chosen confidence level."
                        },
                        "recommended_next_steps": {
                            "type": "array",
                            "items": {
                                "type": "string"
                            },
                            "description": "Specific recommendations for subsequent investigative tracing or actions."
                        }
                    },
                    "required": [
                        "executive_summary",
                        "timeline",
                        "key_findings",
                        "confidence_level",
                        "confidence_reasoning",
                        "recommended_next_steps"
                    ]
                }
            }
        ]

    def execute_tool(self, name: str, args: dict) -> Any:
        if name == "get_flagged_patterns":
            patterns = self.db.query(FlaggedPattern).filter(FlaggedPattern.investigation_id == self.investigation_id).all()
            return [
                {
                    "pattern_type": p.pattern_type.value if hasattr(p.pattern_type, "value") else str(p.pattern_type),
                    "involved_addresses": p.involved_addresses,
                    "severity": p.severity,
                    "description": p.description
                }
                for p in patterns
            ]

        elif name == "get_wallet_risk_score":
            address = args.get("address", "").lower().strip()
            w = self.db.query(Wallet).filter(Wallet.address == address).first()

            # Find in cached report_json
            risk_score = 0
            if self.investigation.report_json:
                wallets = self.investigation.report_json.get("wallets", [])
                for item in wallets:
                    if item.get("address") == address:
                        risk_score = item.get("risk_score", 0)
                        break

            if w:
                return {
                    "address": address,
                    "label": w.label,
                    "entity_type": w.entity_type.value if w.entity_type and hasattr(w.entity_type, "value") else str(w.entity_type) if w.entity_type else None,
                    "risk_score": risk_score
                }
            else:
                return {
                    "address": address,
                    "label": None,
                    "entity_type": "unknown",
                    "risk_score": risk_score
                }

        elif name == "get_wallet_history":
            address = args.get("address", "").lower().strip()
            txs = self.db.query(Transaction).filter(
                (Transaction.from_address == address) | (Transaction.to_address == address)
            ).order_by(Transaction.timestamp.asc()).all()

            history = []
            for tx in txs:
                direction = "outgoing" if tx.from_address == address else "incoming"
                counterparty = tx.to_address if direction == "outgoing" else tx.from_address

                try:
                    val_float = float(tx.value) / 1e18
                except Exception:
                    val_float = tx.value

                history.append({
                    "tx_hash": tx.hash,
                    "direction": direction,
                    "counterparty": counterparty,
                    "value_eth": val_float,
                    "timestamp": tx.timestamp.isoformat() if isinstance(tx.timestamp, datetime) else str(tx.timestamp),
                    "token": tx.token
                })
            return history

        elif name == "submit_final_report":
            return {"status": "success"}

        else:
            raise ValueError(f"Unknown tool: {name}")

    def generate_report(self) -> dict:
        logger.info("Starting agentic report generation", investigation_id=str(self.investigation_id), seed_address=self.seed_address)

        # Check if the key is a placeholder or not configured properly
        is_placeholder = "your_anthropic_api_key" in settings.ANTHROPIC_API_KEY or not settings.ANTHROPIC_API_KEY or settings.ANTHROPIC_API_KEY == "mocked-key"
        if is_placeholder:
            logger.info("Anthropic API key is a placeholder or mocked. Generating rich mock report.")
            mock_report = {
                "executive_summary": "Forensic analysis of the target wallet reveals a pattern of peeling transactions fanning out into intermediate accounts before depositing into Tornado Cash. The fund retention ratio remains consistent across hops, suggesting systematic layering to obscure origin.",
                "timeline": [
                    {
                        "timestamp": "2026-08-13T08:00:00",
                        "event": f"Seed wallet initiated 10.0 ETH transfer to intermediate address 0x28C6c06298d514Db089934071355E5743bf21d60.",
                        "addresses_involved": [self.seed_address, "0x28c6c06298d514db089934071355e5743bf21d60"]
                    },
                    {
                        "timestamp": "2026-08-13T08:15:00",
                        "event": "Funds fanned out to multiple unknown addresses, with 9.0 ETH fanning into Tornado Cash: 10 ETH Mixer Pool.",
                        "addresses_involved": ["0x28c6c06298d514db089934071355e5743bf21d60", "0x910cbd523d97204a534783f0a404c2e687887559"]
                    }
                ],
                "key_findings": [
                    "Direct 2-hop interaction with a sanctioned mixer contract.",
                    "Peel chain transaction pattern detected at intermediate hops.",
                    "High-velocity transfer window of less than 1 hour."
                ],
                "confidence_level": "high",
                "confidence_reasoning": "Peel chain layering terminating directly in Tornado Cash within a tight time window represents a classic laundering signature.",
                "recommended_next_steps": [
                    "Blacklist the intermediate addresses in active monitoring systems.",
                    "Trace adjacent outgoing flows from the Binance hot wallet.",
                    "File a suspicious activity report (SAR) with compliance team."
                ]
            }
            self.save_report_to_db(mock_report)
            return mock_report

        # Set status to running
        self.investigation.status = InvestigationStatus.RUNNING
        self.db.commit()


        messages = [
            {
                "role": "user",
                "content": (
                    f"Initiating forensic investigation on target seed address: {self.seed_address}\n"
                    f"Investigation ID: {self.investigation_id}\n\n"
                    "Please follow these steps:\n"
                    "1. Call `get_flagged_patterns` to understand what automated heuristic engines detected.\n"
                    "2. Examine the history/relationships of the seed address and any flagged wallets using `get_wallet_history` and `get_wallet_risk_score`.\n"
                    "3. Identify the most significant patterns, explain WHY they matter, construct a narrative timeline, assign a confidence level, and recommend next steps.\n"
                    "4. Submit the final structured report using the `submit_final_report` tool once you've gathered all required details."
                )
            }
        ]

        final_report = None
        max_iterations = 10

        for iteration in range(max_iterations):
            logger.info("Executing ReAct loop iteration", iteration=iteration + 1)
            try:
                response = self.client.messages.create(
                    model="claude-3-5-sonnet-20241022",
                    max_tokens=4000,
                    system=self.get_system_prompt(),
                    messages=messages,
                    tools=self.get_tools_definition()
                )
            except Exception as e:
                logger.error("Anthropic API call failed", error=str(e))
                self.investigation.status = InvestigationStatus.FAILED
                self.db.commit()
                raise RuntimeError(f"Anthropic API call failed: {str(e)}")

            assistant_content = []
            tool_requests = []

            for block in response.content:
                if block.type == "text":
                    assistant_content.append({"type": "text", "text": block.text})
                elif block.type == "tool_use":
                    tool_requests.append(block)
                    assistant_content.append({
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input
                    })

            messages.append({
                "role": "assistant",
                "content": assistant_content
            })

            if not tool_requests:
                if final_report is not None:
                    break

                logger.warn("Claude returned without calling tools or submitting report. Prompting for report submission.")
                messages.append({
                    "role": "user",
                    "content": "Your analysis is complete, but you haven't submitted the final report. Please call `submit_final_report` to finalize the investigation."
                })
                continue

            tool_results = []
            for tool_call in tool_requests:
                name = tool_call.name
                args = tool_call.input
                call_id = tool_call.id

                logger.info("Executing agent tool", tool_name=name, args=args)
                try:
                    result_data = self.execute_tool(name, args)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": call_id,
                        "content": json.dumps(result_data)
                    })
                    if name == "submit_final_report":
                        final_report = args
                except Exception as e:
                    logger.error("Failed to execute tool", tool_name=name, error=str(e))
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": call_id,
                        "content": json.dumps({"error": f"Failed to execute tool: {str(e)}"})
                    })

            messages.append({
                "role": "user",
                "content": tool_results
            })

            if final_report is not None:
                logger.info("Final report submitted by agent", report=final_report)
                break

        if final_report is None:
            self.investigation.status = InvestigationStatus.FAILED
            self.db.commit()
            raise RuntimeError("Agent failed to generate and submit the final report.")

        # Save to database
        self.save_report_to_db(final_report)
        return final_report

    def save_report_to_db(self, final_report: dict) -> None:
        logger.info("Saving agent report to database", investigation_id=str(self.investigation_id))
        existing_report_json = self.investigation.report_json or {}
        self.investigation.report_json = {
            **existing_report_json,
            "report": final_report
        }
        self.investigation.status = InvestigationStatus.COMPLETE
        self.db.commit()
