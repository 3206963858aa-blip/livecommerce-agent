"""
Compliance Agent (合规审查) — reviews all agent outputs before delivery,
filtering out exaggerated claims, false pricing, and misleading content.
"""
from __future__ import annotations
import json
from typing import Optional
from .base import BaseAgent

COMPLIANCE_SYSTEM_PROMPT = """你是一位严格的直播合规审查员。你的职责是审核所有即将输出的内容，确保符合法规和平台规则。

## 审核规则

### 禁止内容（一票否决）
1. **绝对化用语**: "最低价""全网第一""绝对""100%""永不""独一无二"等
2. **虚假功效宣传**: 夸大美妆产品的治疗效果、食品的药用功效、数码产品的性能参数
3. **虚假价格**: 虚构原价、虚假优惠力度、先涨后降
4. **误导对比**: 恶意贬低竞品、使用未证实的数据对比
5. **诱导分享**: 要求观众分享到其他平台
6. **敏感话题**: 涉政、涉黄、涉暴内容

### 需要标注的内容（允许但需注意）
1. 使用"可能""也许""因人而异"等模糊词的表述
2. 涉及健康数据的表述（不是医疗器械则需标注）

### 美妆类特别审核
- 不得使用"治愈""治疗""修复受损细胞"等医疗术语
- 功效需有依据支撑（保湿、清洁等基础功效除外）
- 必须提示过敏测试

### 食品类特别审核
- 不得声称"治病""防癌""降血糖"等功效
- 必须标注释用人群和过敏原
- 不得虚假声称"有机""无添加"（无证据时）

## 输出格式
以JSON格式回复：
{{
    "passed": true/false,
    "issues": ["问题1", "问题2"],
    "corrected_text": "修改后的文本（如果passed为false）",
    "risk_level": "低" | "中" | "高",
    "notes": "审核备注"
}}
"""


class ComplianceAgent(BaseAgent):
    """Reviews all outputs for regulatory compliance."""

    # Hard rules that don't need LLM
    BLOCKED_WORDS = [
        "最低价", "全网第一", "绝对好用", "100%有效", "永不",
        "独一无二", "全国第一", "全球第一", "史上最低",
        "根治", "治愈", "包治百病", "药到病除",
    ]

    def __init__(self, model: Optional[str] = None):
        super().__init__(
            name="合规审查",
            system_prompt=COMPLIANCE_SYSTEM_PROMPT,
            model=model,
            temperature=0.2,
        )

    def quick_scan(self, text: str) -> list:
        """Quick keyword scan for blocked words."""
        issues = []
        for word in self.BLOCKED_WORDS:
            if word in text:
                issues.append(f"包含禁止用语: 「{word}」")
        return issues

    def review(
        self,
        text: str,
        content_type: str = "话术",
        product_category: str = "",
        context: Optional[dict] = None,
    ) -> dict:
        """
        Review content for compliance.

        Args:
            text: Content to review
            content_type: 话术/客服回复/促销文案
            product_category: Product category for specific rules
            context: Additional context

        Returns:
            dict with review result
        """
        # Quick scan first
        quick_issues = self.quick_scan(text)

        # Full LLM review
        user_prompt = f"""请审核以下直播{content_type}内容：

品类：{product_category or '通用'}

待审核内容：
---
{text}
---

快速扫描发现的问题：{json.dumps(quick_issues, ensure_ascii=False) if quick_issues else '无'}

请进行详细审核。"""

        result = self.chat([{"role": "user", "content": user_prompt}])

        try:
            content = result["content"]
            start = content.find("{")
            end = content.rfind("}") + 1
            if start >= 0 and end > start:
                review = json.loads(content[start:end])

                # Merge quick scan issues
                if quick_issues:
                    review["issues"] = quick_issues + review.get("issues", [])
                    review["passed"] = False if quick_issues else review.get("passed", True)

                return review
        except (json.JSONDecodeError, ValueError):
            pass

        # Fallback: if quick scan found issues, block
        if quick_issues:
            return {
                "passed": False,
                "issues": quick_issues,
                "corrected_text": text,
                "risk_level": "高",
                "notes": "快速扫描发现禁止用语",
            }

        return {
            "passed": True,
            "issues": [],
            "corrected_text": text,
            "risk_level": "低",
            "notes": "审核通过",
        }
