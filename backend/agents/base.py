"""
Base agent class with LLM call wrapper and function calling support.
Uses OpenAI-compatible API.
"""
from __future__ import annotations
import json
import os
from typing import Optional, Any
from openai import OpenAI


class BaseAgent:
    """Base class for all agents with LLM integration."""

    def __init__(
        self,
        name: str,
        system_prompt: str,
        model: Optional[str] = None,
        temperature: float = 0.7,
    ):
        self.name = name
        self.system_prompt = system_prompt
        self.model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")
        self.temperature = temperature
        self.client = self._init_client()

    def _init_client(self) -> OpenAI:
        api_key = os.getenv("OPENAI_API_KEY", "sk-placeholder")
        base_url = os.getenv("OPENAI_BASE_URL", None)

        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url

        return OpenAI(**kwargs)

    def chat(
        self,
        messages: list,
        tools: Optional[list] = None,
        tool_choice: str = "auto",
    ) -> dict:
        """
        Send a chat completion request with optional function calling.

        Returns dict with:
            - content: str (may be None if tool_calls)
            - tool_calls: list[dict]
            - finish_reason: str
        """
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }

        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = tool_choice

        try:
            response = self.client.chat.completions.create(**kwargs)
        except Exception as e:
            return {
                "content": f"[{self.name} LLM调用异常: {str(e)}]",
                "tool_calls": [],
                "finish_reason": "error",
            }

        choice = response.choices[0]
        message = choice.message

        result = {
            "content": message.content or "",
            "tool_calls": [],
            "finish_reason": choice.finish_reason,
        }

        if message.tool_calls:
            for tc in message.tool_calls:
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                result["tool_calls"].append({
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": args,
                })

        return result

    def execute_tools(self, tool_calls: list) -> list:
        """Execute tool calls and return results."""
        from ..tools import (
            calculate_discount,
            check_inventory,
            recommend_products,
            search_product,
            get_shipping_info,
        )

        tool_map = {
            "calculate_discount": calculate_discount,
            "check_inventory": check_inventory,
            "recommend_products": recommend_products,
            "search_product": search_product,
            "get_shipping_info": get_shipping_info,
        }

        results = []
        for tc in tool_calls:
            fn_name = tc["name"]
            fn_args = tc.get("arguments", {})

            if fn_name in tool_map:
                try:
                    output = tool_map[fn_name](**fn_args)
                    results.append({
                        "tool_call_id": tc["id"],
                        "name": fn_name,
                        "result": json.dumps(output, ensure_ascii=False),
                    })
                except Exception as e:
                    results.append({
                        "tool_call_id": tc["id"],
                        "name": fn_name,
                        "result": json.dumps({"error": str(e)}, ensure_ascii=False),
                    })
            else:
                results.append({
                    "tool_call_id": tc["id"],
                    "name": fn_name,
                    "result": json.dumps({"error": f"未知工具: {fn_name}"}),
                })

        return results

    def full_chat(
        self,
        user_message: str,
        tools: Optional[list] = None,
        context: Optional[list] = None,
        max_rounds: int = 3,
    ) -> dict:
        """
        Complete chat flow with tool execution loop.

        Returns dict with:
            - final_response: str
            - tool_calls_made: list[dict]
            - rounds: int
        """
        messages = [{"role": "system", "content": self.system_prompt}]
        if context:
            messages.extend(context)
        messages.append({"role": "user", "content": user_message})

        all_tool_calls = []
        rounds = 0

        while rounds < max_rounds:
            response = self.chat(messages, tools=tools)

            if response["tool_calls"]:
                all_tool_calls.extend(response["tool_calls"])
                tool_results = self.execute_tools(response["tool_calls"])

                # Append assistant message with tool calls
                messages.append({
                    "role": "assistant",
                    "content": response["content"] or "",
                    "tool_calls": [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                            },
                        }
                        for tc in response["tool_calls"]
                    ],
                })

                # Append tool results
                for tr in tool_results:
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tr["tool_call_id"],
                        "content": tr["result"],
                    })

                rounds += 1
            else:
                # Final text response
                return {
                    "final_response": response["content"],
                    "tool_calls_made": all_tool_calls,
                    "rounds": rounds + 1,
                }

        # Max rounds reached, get final response
        final = self.chat(messages, tools=None)
        return {
            "final_response": final["content"],
            "tool_calls_made": all_tool_calls,
            "rounds": rounds,
        }
