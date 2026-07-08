"""
Live Commerce Orchestrator — LangGraph-based multi-agent workflow.
Routes messages to appropriate agents and coordinates compliance review.
"""
from __future__ import annotations
import json
from typing import Optional, TypedDict
from datetime import datetime

from .base import BaseAgent
from .host_agent import HostAgent
from .customer_service import CustomerServiceAgent
from .field_control import FieldControlAgent
from .compliance import ComplianceAgent
from ..tools import TOOL_DEFINITIONS
from ..database import get_connection


# Minimal LangGraph state definition (works without langgraph installed)
class OrchestratorState(TypedDict):
    session_id: int
    input_message: str
    input_type: str  # chat, script, control
    user_name: str
    script_type: str
    product_id: int
    style: str
    audience_profile: str
    sentiment: str
    intent: str
    is_objection: bool
    objection_type: str
    response: str
    tool_calls: list
    agent_trace: list
    compliance_passed: bool
    compliance_notes: str
    field_control_action: str


class LiveCommerceOrchestrator:
    """
    Orchestrates the multi-agent live commerce workflow.
    Uses a simple state-machine approach (compatible with LangGraph concepts).
    """

    def __init__(self, model: Optional[str] = None):
        self.model = model
        self.host = HostAgent(model=model)
        self.cs = CustomerServiceAgent(model=model)
        self.field_control = FieldControlAgent(model=model)
        self.compliance = ComplianceAgent(model=model)
        self._context_loaded = False

    def load_session_context(self, session_id: int):
        """Load products and session info for all agents."""
        with get_connection() as conn:
            session = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()

            if not session:
                raise ValueError(f"Session {session_id} not found")

            session_data = dict(session)
            product_ids = json.loads(session_data.get("product_ids", "[]"))

            if product_ids:
                placeholders = ",".join("?" * len(product_ids))
                rows = conn.execute(
                    f"SELECT * FROM products WHERE id IN ({placeholders})",
                    product_ids,
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM products").fetchall()

        products = []
        for row in rows:
            p = dict(row)
            p["selling_points"] = json.loads(p.get("selling_points", "[]"))
            p["discount_rule"] = json.loads(p.get("discount_rule", "{}"))
            p["target_audience"] = json.loads(p.get("target_audience", "[]"))
            products.append(p)

        session_data["product_ids"] = product_ids
        self.host.set_context(products, session_data)
        self.cs.set_context(products)
        self._context_loaded = True

        return products, session_data

    def process_chat(self, session_id: int, message: str, user_name: str = "") -> dict:
        """
        Process a bullet chat message through the multi-agent pipeline.

        Flow:
        1. CS Agent answers (with tool calls if needed)
        2. Compliance reviews the response
        3. Log to database
        """
        if not self._context_loaded:
            self.load_session_context(session_id)

        agent_trace = []
        tool_calls_made = []

        # Step 1: CS Agent handles the question
        cs_result = self.cs.answer(
            message=message,
            user_name=user_name,
            tools=TOOL_DEFINITIONS,
        )
        agent_trace.append("客服Agent")
        tool_calls_made = cs_result.get("tool_calls", [])

        # Step 2: Compliance review
        compliance_result = self.compliance.review(
            text=cs_result["response"],
            content_type="客服回复",
            product_category="",
        )
        agent_trace.append("合规审查Agent")

        final_response = cs_result["response"]
        if not compliance_result.get("passed", True):
            corrected = compliance_result.get("corrected_text", "")
            if corrected:
                final_response = corrected
            agent_trace.append("⚠️ 合规修改")

        # Step 3: Log to database
        self._log_chat(
            session_id=session_id,
            user_name=user_name,
            message=message,
            sentiment=cs_result["sentiment"],
            intent=cs_result.get("objection", {}).get("objection_type", ""),
            response=final_response,
            tool_calls=tool_calls_made,
            is_objection=cs_result.get("objection", {}).get("is_objection", False),
            agent_trace=agent_trace,
        )

        # Log tool calls
        for tc in tool_calls_made:
            self._log_tool_call(session_id, tc)

        return {
            "response": final_response,
            "sentiment": cs_result["sentiment"],
            "objection": cs_result.get("objection", {}),
            "tool_calls": tool_calls_made,
            "agent_trace": agent_trace,
            "compliance_passed": compliance_result.get("passed", True),
            "compliance_notes": compliance_result.get("notes", ""),
        }

    def process_script(
        self,
        session_id: int,
        script_type: str,
        product_id: Optional[int] = None,
        style: str = "亲切自然",
    ) -> dict:
        """
        Generate a live-streaming script segment through Host Agent + Compliance.
        """
        if not self._context_loaded:
            self.load_session_context(session_id)

        agent_trace = ["主播Agent"]

        script_result = self.host.generate_script(
            script_type=script_type,
            product_id=product_id,
            style=style,
        )

        # Compliance review
        compliance_result = self.compliance.review(
            text=script_result["content"],
            content_type="话术",
            product_category="",
        )
        agent_trace.append("合规审查Agent")

        final_content = script_result["content"]
        if not compliance_result.get("passed", True):
            corrected = compliance_result.get("corrected_text", "")
            if corrected:
                final_content = corrected
            agent_trace.append("⚠️ 合规修改")

        return {
            "script_type": script_type,
            "content": final_content,
            "product_name": script_result.get("product_name"),
            "agent_trace": agent_trace,
            "compliance_passed": compliance_result.get("passed", True),
        }

    def process_field_control(
        self,
        session_id: int,
        current_product_id: Optional[int] = None,
        product_elapsed_minutes: float = 0,
    ) -> dict:
        """
        Run field control analysis.
        """
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT * FROM chat_logs
                   WHERE session_id = ?
                   ORDER BY timestamp DESC LIMIT 20""",
                (session_id,),
            ).fetchall()

        recent_chats = [dict(r) for r in rows]

        result = self.field_control.analyze(
            recent_chats=recent_chats,
            current_product_id=current_product_id,
            product_elapsed_minutes=product_elapsed_minutes,
            viewer_count=len(recent_chats) * 5,  # rough estimate
        )

        return result

    def _log_chat(
        self,
        session_id: int,
        user_name: str,
        message: str,
        sentiment: str,
        intent: str,
        response: str,
        tool_calls: list,
        is_objection: bool,
        agent_trace: list,
    ):
        """Log chat interaction to database."""
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO chat_logs
                   (session_id, user_name, message, sentiment, intent,
                    agent_type, response, tool_calls, is_objection)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session_id,
                    user_name,
                    message,
                    sentiment,
                    intent or "",
                    " | ".join(agent_trace),
                    response,
                    json.dumps(tool_calls, ensure_ascii=False),
                    1 if is_objection else 0,
                ),
            )

    def _log_tool_call(self, session_id: int, tool_call: dict):
        """Log tool call to database."""
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO tool_call_logs
                   (session_id, tool_name, input_params, output_result, success)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    session_id,
                    tool_call.get("name", ""),
                    json.dumps(tool_call.get("arguments", {}), ensure_ascii=False),
                    json.dumps(tool_call.get("result", {}), ensure_ascii=False),
                    1,
                ),
            )
