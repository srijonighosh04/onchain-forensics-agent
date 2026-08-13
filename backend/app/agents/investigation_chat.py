import json
import uuid
from datetime import datetime
from typing import Any, List, Optional
import structlog
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import anthropic

from app.core.config import settings
from app.models.investigation import Investigation
from app.models.flagged_pattern import FlaggedPattern
from app.models.wallet import Wallet
from app.models.transaction import Transaction

logger = structlog.get_logger()

class ChatMessage(BaseModel):
    role: str = Field(..., description="Role of the sender: 'user' or 'assistant'")
    content: str = Field(..., description="Content of the message")

class ChatRequestSchema(BaseModel):
    message: str = Field(..., description="The user's follow-up question")
    conversation_history: Optional[List[ChatMessage]] = Field(None, description="The message history for context")

class ChatResponseSchema(BaseModel):
    response: str = Field(..., description="The agent's reply")
    conversation_history: List[ChatMessage] = Field(..., description="The updated message history")

class InvestigationChatAgent:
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

    def compile_workspace_context(self) -> str:
        report_json = self.investigation.report_json or {}
        wallets = report_json.get("wallets", [])
        report_summary = report_json.get("report", {})
        
        # Format wallets list
        wallets_str = ""
        for w in wallets:
            wallets_str += f"- Address: {w.get('address')}, Label: {w.get('label') or 'N/A'}, Entity Type: {w.get('entity_type') or 'unknown'}, Risk Score: {w.get('risk_score', 0)}\n"
            
        # Format report summary
        report_str = json.dumps(report_summary, indent=2)
        
        context = (
            f"Investigation Workspace:\n"
            f"- Investigation ID: {self.investigation_id}\n"
            f"- Seed Wallet Address: {self.seed_address}\n"
            f"- Seed Wallet Risk Score: {self.investigation.risk_score or 'N/A'}\n\n"
            f"Wallets inside the Investigation Graph:\n"
            f"{wallets_str}\n"
            f"Generated Forensic Compliance Report Details:\n"
            f"{report_str}\n"
        )
        return context

    def get_system_prompt(self) -> str:
        workspace_context = self.compile_workspace_context()
        return (
            "You are a Senior Financial Crimes Investigator handling follow-up conversation about a forensic investigation.\n"
            "Your answers must be precise, evidence-based, professional, and strictly grounded in the database data of this investigation.\n\n"
            f"{workspace_context}\n\n"
            "GROUNDING RULES:\n"
            "1. ONLY discuss wallets, transactions, and patterns that are part of this investigation workspace.\n"
            "2. If asked about a wallet address, transaction hash, or pattern that does NOT exist in the workspace list above, you MUST verify if it exists by using your tools first (e.g., `get_wallet_connections` or `get_transaction_details`).\n"
            "3. If your tools show the wallet or transaction is not found or has no connection to the investigation graph, you MUST state that it is outside the scope of the current graph/investigation and decline to speculate or answer further about it.\n"
            "4. Never invent transaction histories, values, or pattern details that are not in the data.\n\n"
            "INSTRUCTIONS FOR CONVERSATION:\n"
            "- Explain patterns and entities clearly. For example, explain how structuring, peel chains, or mixer contacts combine to form a risk rating.\n"
            "- Be concise and professional.\n"
            "- If the user asks a question requiring deeper tracing (like wallet connections, transaction values, or pattern details), call the appropriate tool first to fetch the data, then answer based on the tool result."
        )

    def get_tools_definition(self) -> list[dict]:
        return [
            {
                "name": "get_transaction_details",
                "description": "Fetch details of a specific transaction hash in the database, including block number, from/to address, value in ETH, and timestamp.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "tx_hash": {
                            "type": "string",
                            "description": "The transaction hash (0x...)"
                        }
                    },
                    "required": ["tx_hash"]
                }
            },
            {
                "name": "get_wallet_connections",
                "description": "Retrieve adjacent connections and transaction lists (incoming/outgoing) involving a specific wallet address.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "address": {
                            "type": "string",
                            "description": "The EVM wallet address (0x...)"
                        }
                    },
                    "required": ["address"]
                }
            },
            {
                "name": "get_pattern_evidence",
                "description": "Retrieve full details and descriptions of a specific flagged pattern by its pattern ID (integer).",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "pattern_id": {
                            "type": "integer",
                            "description": "The ID of the flagged pattern (e.g., 1, 2)"
                        }
                    },
                    "required": ["pattern_id"]
                }
            }
        ]

    def execute_tool(self, name: str, args: dict) -> Any:
        if name == "get_transaction_details":
            tx_hash = args.get("tx_hash", "").lower().strip()
            tx = self.db.query(Transaction).filter(Transaction.hash == tx_hash).first()
            if tx:
                try:
                    val_float = float(tx.value) / 1e18
                except Exception:
                    val_float = tx.value
                return {
                    "hash": tx.hash,
                    "from_address": tx.from_address,
                    "to_address": tx.to_address,
                    "value_eth": val_float,
                    "timestamp": tx.timestamp.isoformat() if isinstance(tx.timestamp, datetime) else str(tx.timestamp),
                    "block_number": tx.block_number,
                    "token": tx.token
                }
            else:
                return {"hash": tx_hash, "error": "Transaction not found in the database."}

        elif name == "get_wallet_connections":
            address = args.get("address", "").lower().strip()
            txs = self.db.query(Transaction).filter(
                (Transaction.from_address == address) | (Transaction.to_address == address)
            ).order_by(Transaction.timestamp.asc()).all()

            connections = []
            for tx in txs:
                direction = "outgoing" if tx.from_address == address else "incoming"
                counterparty = tx.to_address if direction == "outgoing" else tx.from_address
                try:
                    val_float = float(tx.value) / 1e18
                except Exception:
                    val_float = tx.value
                connections.append({
                    "tx_hash": tx.hash,
                    "direction": direction,
                    "counterparty": counterparty,
                    "value_eth": val_float,
                    "timestamp": tx.timestamp.isoformat() if isinstance(tx.timestamp, datetime) else str(tx.timestamp)
                })
            return {"address": address, "total_transactions": len(connections), "connections": connections}

        elif name == "get_pattern_evidence":
            pattern_id = args.get("pattern_id")
            try:
                pattern_id_int = int(pattern_id)
            except (ValueError, TypeError):
                return {"pattern_id": pattern_id, "error": "Invalid pattern_id format. Must be an integer."}

            p = self.db.query(FlaggedPattern).filter(FlaggedPattern.id == pattern_id_int).first()
            if p:
                return {
                    "id": p.id,
                    "pattern_type": p.pattern_type.value if hasattr(p.pattern_type, "value") else str(p.pattern_type),
                    "severity": p.severity,
                    "description": p.description,
                    "involved_addresses": p.involved_addresses
                }
            else:
                return {"pattern_id": pattern_id_int, "error": "Flagged pattern not found in the database."}

        else:
            raise ValueError(f"Unknown tool: {name}")

    def chat(self, message: str, conversation_history: List[dict]) -> tuple[str, List[dict]]:
        # Check if the key is a placeholder or not configured properly
        is_placeholder = "your_anthropic_api_key" in settings.ANTHROPIC_API_KEY or not settings.ANTHROPIC_API_KEY or settings.ANTHROPIC_API_KEY == "mocked-key"
        if is_placeholder:
            logger.info("Anthropic API key is a placeholder or mocked. Generating mock chat response.")
            mock_replies = {
                "why is wallet": "The seed wallet is flagged due to high-risk transactions: a direct transfer of 10 ETH to an intermediate address, which subsequently fanned out 90% of the funds into a Tornado Cash mixer pool within a tight 15-minute window.",
                "highest risk": "The highest risk wallet in the graph is the Tornado Cash Pool (0x910cbd523d97204a534783f0a404c2e687887559) with a score of 80. The seed wallet has a risk score of 70 due to its direct high-velocity peeling and mixer integration path.",
                "total volume": "The total volume traced through the transaction graph is 10.0 ETH, originating from the seed wallet.",
            }
            
            query = message.lower()
            reply = "Based on the forensic workspace, the seed wallet shows active structuring and layering behavior, terminating in a sanctioned mixer pool."
            for k, v in mock_replies.items():
                if k in query:
                    reply = v
                    break
                    
            updated_history = list(conversation_history)
            updated_history.append({"role": "user", "content": message})
            updated_history.append({"role": "assistant", "content": reply})
            return reply, updated_history

        # Prepare message history for Claude
        api_messages = []
        for msg in conversation_history:
            api_messages.append({
                "role": msg["role"],
                "content": msg["content"]
            })

        # Append the new user message
        api_messages.append({
            "role": "user",
            "content": message
        })

        max_iterations = 5
        final_answer = ""

        for iteration in range(max_iterations):
            logger.info("Executing Chat ReAct loop iteration", iteration=iteration + 1)
            try:
                response = self.client.messages.create(
                    model="claude-3-5-sonnet-20241022",
                    max_tokens=2000,
                    system=self.get_system_prompt(),
                    messages=api_messages,
                    tools=self.get_tools_definition()
                )
            except Exception as e:
                logger.error("Anthropic Chat API call failed", error=str(e))
                raise RuntimeError(f"Anthropic Chat API call failed: {str(e)}")

            assistant_content = []
            tool_requests = []

            for block in response.content:
                if block.type == "text":
                    assistant_content.append({"type": "text", "text": block.text})
                    final_answer = block.text
                elif block.type == "tool_use":
                    tool_requests.append(block)
                    assistant_content.append({
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input
                    })

            api_messages.append({
                "role": "assistant",
                "content": assistant_content
            })

            if not tool_requests:
                break

            tool_results = []
            for tool_call in tool_requests:
                name = tool_call.name
                args = tool_call.input
                call_id = tool_call.id

                logger.info("Executing chat agent tool", tool_name=name, args=args)
                try:
                    result_data = self.execute_tool(name, args)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": call_id,
                        "content": json.dumps(result_data)
                    })
                except Exception as e:
                    logger.error("Failed to execute chat tool", tool_name=name, error=str(e))
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": call_id,
                        "content": json.dumps({"error": f"Failed to execute tool: {str(e)}"})
                    })

            api_messages.append({
                "role": "user",
                "content": tool_results
            })

        # Format updated simplified history (only text exchanges) for next prompt
        updated_history = []
        for msg in conversation_history:
            updated_history.append(msg)
        updated_history.append({"role": "user", "content": message})
        updated_history.append({"role": "assistant", "content": final_answer})

        return final_answer, updated_history
