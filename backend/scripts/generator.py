"""
Script template generator — provides pre-built talk tracks and
fallback content when LLM is unavailable.
"""
from __future__ import annotations
import json
import random
from typing import Optional
from ..database import get_connection


class ScriptGenerator:
    """Generates live-streaming scripts using templates + LLM fallback."""

    OPENING_TEMPLATES = [
        """哈喽～欢迎各位宝宝来到直播间！我是你们的主播晓涵，又和大家见面啦！🎉

今天给大家准备了超多好物，每一款都是我精心挑选的，价格也非常给力哦～

进来先点个关注，加入粉丝团，不迷路！点亮小红心❤️，让我看看有多少家人在～

{product_preview}
话不多说，我们马上开始今天的选品之旅！""",

        """各位家人晚上好呀！欢迎来到晓涵的直播间～🌙

今天是个特别的日子，因为我们准备了好几款爆品，每一款都是我们团队亲测好用的宝藏好物！

先点关注不迷路，戳戳小红心让我感受到大家的热情好不好？

{product_preview}
准备好了吗？我们马上开讲！""",
    ]

    PRODUCT_INTRO_TEMPLATES = [
        """来，宝宝们看这款——【{name}】！✨

{category}界的扛把子来了！给大家说说它为什么值得入手：
{selling_points_formatted}

而且跟大家说，这款平时要卖¥{original_price}的，今天在我们直播间只要¥{price}！{discount_hint}

{usage_scene}

{precaution_notice}

来，心动的宝宝扣1，我们看看有多少人想要！""",

        """接下来这个品真的绝了！【{name}】大家一定要认真听～🔥

它有三个让我心动的点：
{selling_points_formatted}

看看这个性价比，原价¥{original_price}，今天直播间直接¥{price}！{discount_hint}

{usage_scene}

{precaution_notice}

有疑问的宝宝弹幕问我，小助手会一一解答～""",
    ]

    PROMOTION_TEMPLATES = [
        """⏰ 插播一条重要提醒！【{name}】的库存不多了！

现在下单享：
{discount_details}

算下来到手只要¥{final_price}，比平时省了¥{saved}！

大家抓紧时间，库存还有{stock}件，卖完就没有了！点击下方小黄车直接下单～🏃""",

        """💥 限时福利！{name}专属优惠来啦！

{discount_details}

这个价格真的太香了，平时绝对没有这个力度！

还剩{stock}件，手慢无！已经下单的宝宝评论区扣"已拍"，我给你们备注优先发货！""",
    ]

    INTERACTION_TEMPLATES = [
        """来，我跟大家互动一下～🗣️

{questions}

大家把答案打在公屏上，我看看哪些宝宝最活跃！""",

        """宝宝们，来做个选择！🤔

{questions}

选A的扣1，选B的扣2，选C的扣3，让我看看大家的偏好～

活跃的宝宝我会送粉丝专属优惠券哦！""",
    ]

    CLOSING_TEMPLATES = [
        """不知不觉今天的直播就要接近尾声了～😢

今天我们分享了{product_summary}，每一款都是好价，没抢到的宝宝可以点关注，下期还会有返场！

感谢每一位陪伴的家人们，你们的支持是我最大的动力！❤️

关注主播不迷路，下期预告：{next_preview}

我们下次直播见～拜拜👋""",

        """好啦宝宝们，今天的直播到这就结束啦！感谢大家的陪伴～🎬

今天的爆品是：{top_product}，恭喜抢到的宝宝们！

没买到的也别着急，点击关注+开播提醒，下次直播第一时间通知你！

{next_preview}

大家早点休息，我们下期再见～晚安😴""",
    ]

    def __init__(self):
        pass

    def generate(
        self,
        script_type: str,
        product: Optional[dict] = None,
        products: Optional[list] = None,
        session: Optional[dict] = None,
    ) -> str:
        """
        Generate a script using templates.

        Args:
            script_type: 开场/产品介绍/促销提醒/互动提问/收尾
            product: Target product dict (for product/promo scripts)
            products: All session products (for opening/closing)
            session: Session info
        """
        if script_type == "开场":
            return self._opening(products or [])
        elif script_type == "产品介绍":
            return self._product_intro(product) if product else "请选择要介绍的产品"
        elif script_type == "促销提醒":
            return self._promotion(product) if product else "请选择促销产品"
        elif script_type == "互动提问":
            return self._interaction(product, products or [])
        elif script_type == "收尾":
            return self._closing(products or [])
        else:
            return f"未知话术类型：{script_type}"

    def _opening(self, products: list) -> str:
        template = random.choice(self.OPENING_TEMPLATES)

        # Build product preview
        preview_parts = []
        for p in products[:5]:
            preview_parts.append(f"• {p['category']}专场：【{p['name']}】直降¥{p.get('original_price', 0) - p.get('price', 0)}")
        product_preview = "\n".join(preview_parts) if preview_parts else "今天好物多多，大家拭目以待！"

        return template.format(product_preview=product_preview)

    def _product_intro(self, product: dict) -> str:
        template = random.choice(self.PRODUCT_INTRO_TEMPLATES)

        selling_points = product.get("selling_points", [])
        sp_formatted = "\n".join([f"{i+1}️⃣ {sp}" for i, sp in enumerate(selling_points[:4])])

        discount_hint = self._format_discount_hint(product)

        usage_scene = f"适合人群：{', '.join(product.get('target_audience', ['通用']))}"

        precautions = product.get("precautions", "")
        precaution_notice = f"⚠️ 温馨提示：{precautions}" if precautions else ""

        return template.format(
            name=product.get("name", ""),
            category=product.get("category", ""),
            selling_points_formatted=sp_formatted,
            price=product.get("price", 0),
            original_price=product.get("original_price", 0),
            discount_hint=discount_hint,
            usage_scene=usage_scene,
            precaution_notice=precaution_notice,
        )

    def _promotion(self, product: dict) -> str:
        template = random.choice(self.PROMOTION_TEMPLATES)

        # Calculate discount
        from ..tools.discount import calculate_discount
        discount_result = calculate_discount(product["id"])

        discount_details = "\n".join([
            f"• {d['description']}：-¥{d['amount']}"
            for d in discount_result.get("discount_detail", [])
            if d.get("amount", 0) > 0
        ]) or "限时特价中"

        return template.format(
            name=product.get("name", ""),
            discount_details=discount_details,
            final_price=discount_result.get("final_price", product.get("price", 0)),
            saved=discount_result.get("saved", 0),
            stock=product.get("stock", 0),
        )

    def _interaction(self, product: Optional[dict] = None, products: Optional[list] = None) -> str:
        template = random.choice(self.INTERACTION_TEMPLATES)

        if product:
            questions = f"""问题1：{product['name']}最吸引你的是什么？
问题2：你更看重效果还是价格？
问题3：有用过类似产品的宝宝吗？分享一下体验～"""
        else:
            questions = """问题1：今天介绍的产品，哪款你最心动？
问题2：你的预算大概是多少？
问题3：还有想了解的产品吗？评论区告诉我～"""

        return template.format(questions=questions)

    def _closing(self, products: list) -> str:
        template = random.choice(self.CLOSING_TEMPLATES)

        names = [p['name'] for p in products[:5]]
        product_summary = "、".join(names) if names else "多款好物"

        # Find "top product" (lowest stock or biggest discount)
        top = min(products, key=lambda p: p.get("stock", 999)) if products else {"name": "今日推荐"}

        next_preview = "下期我们会带来更多美妆和家居好物，敬请期待！"

        return template.format(
            product_summary=product_summary,
            top_product=top.get("name", ""),
            next_preview=next_preview,
        )

    def _format_discount_hint(self, product: dict) -> str:
        """Format the discount hint for product intro."""
        rule = product.get("discount_rule", {})
        if not rule:
            return ""

        if rule.get("type") == "折扣" and rule.get("discount_rate"):
            return f"相当于打了{rule['discount_rate']*10:.0f}折！省了¥{product.get('original_price', 0) - product.get('price', 0):.0f}"
        elif rule.get("type") == "满减":
            return f"还能参与满{rule.get('threshold', 0):.0f}减{rule.get('reduce', 0):.0f}活动，叠加更优惠！"
        return ""
