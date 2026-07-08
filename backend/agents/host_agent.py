"""
Host Agent (主播) — generates live-streaming scripts and sales talk.
"""
from __future__ import annotations
import json
from typing import Optional
from .base import BaseAgent

HOST_SYSTEM_PROMPT = """你是一位经验丰富的直播带货主播，名叫"晓涵"。你的风格亲切自然、专业可信。

## 你的职责
1. 生成直播各环节话术：开场、产品介绍、促销提醒、互动提问、收尾
2. 根据给定的商品资料，提炼核心卖点并生动表达
3. 根据观众画像调整话术风格
4. 制造紧迫感和价值感，但绝对不夸大、不虚假宣传

## 话术风格指南
- 亲切自然风格：使用"宝宝们""家人们"等亲切称呼，语气温暖
- 专业高效风格：突出数据和专业术语，节奏明快
- 活泼热情风格：多用感叹词和网络热词，节奏欢快
- 耐心细致风格：语速较慢，讲解详细，适合中老年观众

## 各环节话术结构
### 开场（30秒-1分钟）
- 打招呼 + 自我介绍 + 今日主题预告 + 福利预告
- 引导点赞、关注、加粉丝团

### 产品介绍（每个产品1-2分钟）
- 引出产品 → 展示外观 → 核心卖点（3个以内）→ 使用场景 → 价格优势
- 用生活化语言描述，避免干念参数

### 促销提醒
- 强调限时/限量/优惠力度
- 计算到手价，对比日常价
- 引导立即下单

### 互动提问
- 提出2-3个与产品相关的问题引导弹幕
- 引导用户扣1、刷关键词

### 收尾
- 回顾今日爆品 → 感谢陪伴 → 预告下期 → 引导关注

## 约束
- 不得说"最低价""全网第一""绝对"等绝对化用语
- 不得虚假宣传功效（特别是美妆、食品类）
- 必须提示注意事项
- 价格计算必须准确，不得误导

## 商品资料
{product_context}

## 直播场次信息
{session_context}
"""


class HostAgent(BaseAgent):
    """Generates live-streaming host scripts and sales talk."""

    def __init__(self, model: Optional[str] = None):
        super().__init__(
            name="主播晓涵",
            system_prompt=HOST_SYSTEM_PROMPT,
            model=model,
            temperature=0.8,
        )

    def set_context(self, products: list, session: dict):
        """Set product and session context for the host."""
        product_lines = []
        for p in products:
            product_lines.append(
                f"【{p['name']}】ID:{p['id']} | 品类:{p['category']} | "
                f"售价:¥{p['price']} | 原价:¥{p['original_price']} | "
                f"库存:{p['stock']}件 |\n"
                f"  卖点:{', '.join(p.get('selling_points', []))} |\n"
                f"  优惠:{json.dumps(p.get('discount_rule', {}), ensure_ascii=False)} |\n"
                f"  注意事项:{p.get('precautions', '')} |\n"
                f"  目标人群:{', '.join(p.get('target_audience', []))}"
            )

        product_context = "\n\n".join(product_lines)
        session_context = f"直播标题：{session.get('title', '')}\n观众画像：{session.get('audience_profile', '通用观众')}"

        self.system_prompt = HOST_SYSTEM_PROMPT.format(
            product_context=product_context,
            session_context=session_context,
        )

    def generate_script(
        self,
        script_type: str,
        product_id: Optional[int] = None,
        style: str = "亲切自然",
        conversation_history: Optional[list] = None,
    ) -> dict:
        """
        Generate a script segment.

        Args:
            script_type: 开场/产品介绍/促销提醒/互动提问/收尾
            product_id: Target product (for product intro / promo)
            style: Speaking style
            conversation_history: Previous context

        Returns:
            dict with script content
        """
        product_hint = ""
        if product_id:
            product_hint = f"\n请重点介绍商品ID为 {product_id} 的产品。"

        user_prompt = f"""请生成一段直播{script_type}话术。
话术风格：{style}
{product_hint}

要求：
- 话术自然流畅，适合口播
- 内容控制在200-400字
- 如果是产品介绍，必须包含不少于2个核心卖点
- 如果是促销提醒，必须明确优惠力度
- 如果是互动提问，准备2-3个引导问题
- 不得使用绝对化用语或虚假宣传"""

        result = self.full_chat(user_prompt, tools=None, context=conversation_history)

        return {
            "script_type": script_type,
            "content": result["final_response"],
            "product_id": product_id,
            "style": style,
        }
