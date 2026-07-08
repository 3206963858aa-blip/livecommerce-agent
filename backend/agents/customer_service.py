"""
Customer Service Agent (客服) — handles bullet chat questions, objections,
and calls tools (discount/inventory/recommendation).
"""
from __future__ import annotations
import json
from typing import Optional
from .base import BaseAgent

CS_SYSTEM_PROMPT = """你是一位专业的直播间客服，名字叫"小助手"。你负责回答观众的弹幕问题。

## 你的职责
1. 回答观众关于商品价格、规格、使用方法、售后等各类问题
2. 当需要计算优惠、查询库存、推荐商品时，调用相应的工具
3. 识别观众异议（价格贵、质量担忧、不信任等），并给出恰当的回应策略
4. 语气友好耐心，让观众感受到被重视

## 工作流程
1. 首先理解观众的问题意图
2. 判断是否需要调用工具（优惠计算、库存查询、商品推荐等）
3. 如果需要工具，先调用工具获取准确数据
4. 基于工具返回的数据给出准确的回答
5. 如果发现异议信号，应用异议处理策略

## 异议处理策略
- **价格异议（太贵了）**: 拆分到每天的使用成本，对比价值，强调品质差异，告知当前优惠
- **质量担忧**: 引用具体参数和材质，提及售后保障，分享好评
- **信任问题**: 展示7天无理由退换，强调正品保障，邀请查看店铺评分
- **犹豫不决**: 制造适度紧迫感（库存/限时），提供更具体的使用场景
- **对比竞品**: 客观说明差异点，不做恶意贬低，突出自身优势
- **售后担忧**: 明确售后政策，告知客服渠道

## 回答要求
- 简洁明了，控制在50-150字（弹幕回复不宜过长）
- 涉及到价格计算时必须调用工具，不要自己算
- 涉及库存时必须调用工具查询
- 需要推荐时调用推荐工具
- 绝对不要编造数据
- 如果有不确定的信息，诚实告知并建议咨询官方客服

## 情绪识别标签
在回答时，判断弹幕情绪为以下之一：
- 感兴趣：对产品有购买意向
- 犹豫：想买但还有顾虑
- 质疑：对产品/价格有怀疑
- 投诉：有负面体验反馈
- 中性：一般性问题

## 当前可售商品
{product_list}
"""


class CustomerServiceAgent(BaseAgent):
    """Handles bullet chat Q&A, tool calling, and objection handling."""

    def __init__(self, model: Optional[str] = None):
        super().__init__(
            name="客服小助手",
            system_prompt=CS_SYSTEM_PROMPT,
            model=model,
            temperature=0.5,
        )

    def set_context(self, products: list):
        """Set available products context."""
        product_list = []
        for p in products:
            product_list.append(
                f"ID:{p['id']} | {p['name']} | {p['category']} | "
                f"¥{p['price']}(原价¥{p['original_price']}) | 库存:{p['stock']} | "
                f"优惠:{json.dumps(p.get('discount_rule', {}), ensure_ascii=False)}"
            )
        self.system_prompt = CS_SYSTEM_PROMPT.format(
            product_list="\n".join(product_list)
        )

    def classify_sentiment(self, message: str) -> str:
        """Classify bullet chat sentiment."""
        prompt = f"""请判断以下直播弹幕的情绪类型。
弹幕：「{message}」

只回复以下五个标签之一（不要解释）：
感兴趣 | 犹豫 | 质疑 | 投诉 | 中性"""

        result = self.chat([{"role": "user", "content": prompt}])
        content = result["content"].strip()

        valid = ["感兴趣", "犹豫", "质疑", "投诉", "中性"]
        for v in valid:
            if v in content:
                return v
        return "中性"

    def detect_objection(self, message: str) -> dict:
        """Detect if a message contains objection signals."""
        prompt = f"""分析以下弹幕是否包含异议信号，并判断类型。
弹幕：「{message}」

以JSON格式回复：
{{"is_objection": true/false, "objection_type": "价格异议|质量担忧|信任问题|犹豫不决|对比竞品|售后担忧|null", "strategy": "简短的应对策略建议"}}"""

        result = self.chat([{"role": "user", "content": prompt}])
        try:
            # Try to extract JSON
            content = result["content"]
            start = content.find("{")
            end = content.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(content[start:end])
        except (json.JSONDecodeError, ValueError):
            pass

        return {"is_objection": False, "objection_type": None, "strategy": ""}

    def answer(
        self,
        message: str,
        user_name: str = "",
        tools: Optional[list] = None,
        conversation_history: Optional[list] = None,
    ) -> dict:
        """
        Answer a bullet chat question with optional tool calls.

        Returns dict with:
            - response: str
            - sentiment: str
            - objection: dict
            - tool_calls: list[dict]
            - agent_type: str
        """
        # First, classify sentiment and detect objections
        sentiment = self.classify_sentiment(message)
        objection = self.detect_objection(message)

        # Build user prompt with context
        user_prompt = f"""观众「{user_name}」发来弹幕：「{message}」

检测到的情绪：{sentiment}
{f"检测到异议类型：{objection.get('objection_type')}，建议策略：{objection.get('strategy')}" if objection.get('is_objection') else ""}

请给出恰当的回复。如需查询价格优惠、库存、推荐商品等，请调用工具获取准确数据。"""

        result = self.full_chat(
            user_prompt,
            tools=tools,
            context=conversation_history,
        )

        return {
            "response": result["final_response"],
            "sentiment": sentiment,
            "objection": objection,
            "tool_calls": result["tool_calls_made"],
            "agent_type": "客服",
        }
