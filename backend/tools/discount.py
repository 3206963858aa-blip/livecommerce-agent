"""
Discount calculation tool.
Supports 满减 (threshold discount), 折扣 (percentage discount), and coupon stacking.
"""
from __future__ import annotations
import json
import os
from typing import Optional
from ..database import get_connection

# Coupon definitions
AVAILABLE_COUPONS = {
    "NEW10": {"type": "fixed", "value": 10, "min_order": 150, "description": "新人10元券（满150可用）"},
    "BEAUTY20": {"type": "fixed", "value": 20, "min_order": 250, "description": "美妆20元券（满250可用）"},
    "FOOD15": {"type": "fixed", "value": 15, "min_order": 100, "description": "食品15元券（满100可用）"},
    "TECH50": {"type": "fixed", "value": 50, "min_order": 500, "description": "数码50元券（满500可用）"},
    "HOME10": {"type": "fixed", "value": 10, "min_order": 80, "description": "家居10元券（满80可用）"},
    "FASHION30": {"type": "fixed", "value": 30, "min_order": 200, "description": "服饰30元券（满200可用）"},
    "HEALTH5": {"type": "fixed", "value": 5, "min_order": 50, "description": "健康5元券（满50可用）"},
    "KITCHEN40": {"type": "fixed", "value": 40, "min_order": 350, "description": "厨房40元券（满350可用）"},
    "AUDIO50": {"type": "fixed", "value": 50, "min_order": 400, "description": "音频50元券（满400可用）"},
    "SLEEP20": {"type": "fixed", "value": 20, "min_order": 250, "description": "睡眠20元券（满250可用）"},
    "SUN10": {"type": "fixed", "value": 10, "min_order": 100, "description": "防晒10元券（满100可用）"},
    "KIDS100": {"type": "fixed", "value": 100, "min_order": 1000, "description": "儿童100元券（满1000可用）"},
    "SHOES30": {"type": "fixed", "value": 30, "min_order": 300, "description": "鞋靴30元券（满300可用）"},
    "NEWYEAR": {"type": "percent", "value": 0.1, "min_order": 0, "description": "全场9折券"},
}


def calculate_discount(product_id: int, quantity: int = 1, coupon_code: Optional[str] = None) -> dict:
    """
    Calculate final price after all discounts and coupons.

    Args:
        product_id: Product ID
        quantity: Purchase quantity
        coupon_code: Optional coupon code

    Returns:
        dict with discount calculation details
    """
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()

    if not row:
        return {"error": f"商品ID {product_id} 不存在"}

    product = dict(row)
    product["selling_points"] = json.loads(product.get("selling_points", "[]"))
    product["discount_rule"] = json.loads(product.get("discount_rule", "{}"))
    product["target_audience"] = json.loads(product.get("target_audience", "[]"))

    unit_price = product["price"]
    original_total = unit_price * quantity
    discount_detail = []
    current_total = original_total

    # Step 1: Apply product-level discount rule
    rule = product["discount_rule"]
    if rule.get("type") == "折扣" and rule.get("discount_rate"):
        discount_amount = current_total * (1 - rule["discount_rate"])
        current_total = current_total * rule["discount_rate"]
        discount_detail.append({
            "type": "商品折扣",
            "description": f"享{rule['discount_rate']*10:.0f}折优惠",
            "amount": round(discount_amount, 2),
        })

    elif rule.get("type") == "满减" and rule.get("threshold"):
        if current_total >= rule["threshold"]:
            reduce = rule.get("reduce", 0)
            current_total -= reduce
            discount_detail.append({
                "type": "满减优惠",
                "description": f"满{rule['threshold']:.0f}减{reduce:.0f}",
                "amount": reduce,
            })

    # Step 2: Apply coupon
    coupon_applied = None
    if coupon_code and coupon_code.upper() in AVAILABLE_COUPONS:
        coupon = AVAILABLE_COUPONS[coupon_code.upper()]
        if current_total >= coupon["min_order"]:
            if coupon["type"] == "fixed":
                coupon_amount = coupon["value"]
            else:
                coupon_amount = current_total * coupon["value"]

            current_total -= coupon_amount
            coupon_applied = coupon_code.upper()
            discount_detail.append({
                "type": "优惠券",
                "description": f"使用{coupon_code}：{coupon['description']}",
                "amount": round(coupon_amount, 2),
            })
        else:
            discount_detail.append({
                "type": "优惠券(未生效)",
                "description": f"优惠券{coupon_code}需满{coupon['min_order']}元，当前{coupon['min_order'] - current_total:.0f}元差额",
                "amount": 0,
            })
    elif coupon_code:
        discount_detail.append({
            "type": "优惠券(无效)",
            "description": f"优惠券{coupon_code}不存在或已过期",
            "amount": 0,
        })

    final_price = max(round(current_total, 2), 0)
    saved = round(original_total - final_price, 2)

    return {
        "product_name": product["name"],
        "unit_price": unit_price,
        "quantity": quantity,
        "original_total": original_total,
        "discount_detail": discount_detail,
        "final_price": final_price,
        "saved": saved,
        "coupon_applied": coupon_applied,
    }
