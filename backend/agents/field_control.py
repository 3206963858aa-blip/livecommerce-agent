"""
Field Control Agent (场控) — monitors live room engagement,
sentiment trends, and advises on pacing and product switching.
"""
from __future__ import annotations
import json
from typing import Optional
from .base import BaseAgent

FC_SYSTEM_PROMPT = """你是直播间的场控，负责监控直播节奏和氛围。

## 你的职责
1. 分析弹幕情绪分布和变化趋势
2. 判断当前产品介绍节奏是否合适
3. 建议是否切换产品、调整话术风格或进行互动
4. 识别直播间异常情况（大量负面评论、刷屏等）

## 决策规则
- 当"感兴趣"弹幕占比超过60%时，建议进入逼单环节（限时优惠提醒）
- 当"犹豫"弹幕增多时，建议主播增加使用场景和信任背书
- 当"质疑"弹幕占比超过20%时，建议合规审查介入
- 当"投诉"弹幕超过3条时，建议客服优先处理，并提醒主播注意风险点
- 当弹幕量下降时，建议主播发起互动提问
- 每个产品介绍时间建议3-5分钟，超时建议切换

## 输出格式
以JSON格式回复：
{{
    "action": "继续当前产品" | "切换下一个产品" | "发起互动" | "促销逼单" | "处理投诉" | "调整话术",
    "urgency": "低" | "中" | "高",
    "reason": "决策理由",
    "suggestion": "给主播的具体建议"
}}
"""


class FieldControlAgent(BaseAgent):
    """Monitors live room atmosphere and advises on pacing."""

    def __init__(self, model: Optional[str] = None):
        super().__init__(
            name="场控",
            system_prompt=FC_SYSTEM_PROMPT,
            model=model,
            temperature=0.4,
        )

    def analyze(
        self,
        recent_chats: list,
        current_product_id: Optional[int] = None,
        product_elapsed_minutes: float = 0,
        viewer_count: int = 0,
    ) -> dict:
        """
        Analyze current live room state and suggest actions.

        Args:
            recent_chats: Recent chat logs with sentiment
            current_product_id: Currently featured product
            product_elapsed_minutes: Time on current product
            viewer_count: Current viewer count

        Returns:
            dict with action recommendation
        """
        # Build summary of recent chats
        sentiment_counts = {"感兴趣": 0, "犹豫": 0, "质疑": 0, "投诉": 0, "中性": 0}
        chat_summary = []
        for chat in recent_chats[-20:]:  # Last 20 chats
            s = chat.get("sentiment", "中性")
            sentiment_counts[s] = sentiment_counts.get(s, 0) + 1
            chat_summary.append(f"[{chat.get('user_name','')}] {chat.get('message','')} | 情绪:{s}")

        total = sum(sentiment_counts.values()) or 1
        sentiment_pct = {k: round(v / total * 100, 1) for k, v in sentiment_counts.items()}

        user_prompt = f"""当前直播间状态：
- 当前产品ID：{current_product_id or '无'}
- 已讲解时长：{product_elapsed_minutes:.1f}分钟
- 当前观众数：{viewer_count}
- 最近20条弹幕情绪分布：{json.dumps(sentiment_pct, ensure_ascii=False)}
- 投诉弹幕数：{sentiment_counts.get('投诉', 0)}

最近弹幕示例：
{chr(10).join(chat_summary[-10:])}

请分析当前状态并给出建议。"""

        result = self.chat([{"role": "user", "content": user_prompt}])

        # Parse JSON response
        try:
            content = result["content"]
            start = content.find("{")
            end = content.rfind("}") + 1
            if start >= 0 and end > start:
                parsed = json.loads(content[start:end])
                parsed["sentiment_distribution"] = sentiment_pct
                return parsed
        except (json.JSONDecodeError, ValueError):
            pass

        return {
            "action": "继续当前产品",
            "urgency": "低",
            "reason": "无法解析场控建议，保持当前节奏",
            "suggestion": "维持当前节奏",
            "sentiment_distribution": sentiment_pct,
        }
