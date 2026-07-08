"""
Shipping information tool.
"""
import json
import random
from ..database import get_connection


# Region-based shipping estimates
SHIPPING_DATA = {
    "默认": {"cost": 8.0, "free_threshold": 99, "days": "2-4天"},
    "北京": {"cost": 6.0, "free_threshold": 99, "days": "1-2天"},
    "上海": {"cost": 6.0, "free_threshold": 99, "days": "1-2天"},
    "广州": {"cost": 8.0, "free_threshold": 99, "days": "2-3天"},
    "深圳": {"cost": 8.0, "free_threshold": 99, "days": "2-3天"},
    "成都": {"cost": 10.0, "free_threshold": 99, "days": "3-4天"},
    "武汉": {"cost": 8.0, "free_threshold": 99, "days": "2-3天"},
    "杭州": {"cost": 6.0, "free_threshold": 99, "days": "1-3天"},
    "新疆": {"cost": 20.0, "free_threshold": 199, "days": "5-7天"},
    "西藏": {"cost": 25.0, "free_threshold": 199, "days": "5-7天"},
    "内蒙古": {"cost": 15.0, "free_threshold": 199, "days": "3-5天"},
}


def get_shipping_info(product_id: int, region: str = "默认") -> dict:
    """
    Get shipping cost and estimated delivery time.

    Args:
        product_id: Product ID
        region: Delivery region

    Returns:
        dict with shipping details
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, name, price FROM products WHERE id = ?", (product_id,)
        ).fetchone()

    if not row:
        return {"error": f"商品ID {product_id} 不存在"}

    # Find best matching region
    region_info = SHIPPING_DATA.get(region)
    if not region_info:
        # Fuzzy match
        for key in SHIPPING_DATA:
            if key in region or region in key:
                region_info = SHIPPING_DATA[key]
                region = key
                break
        if not region_info:
            region_info = SHIPPING_DATA["默认"]
            region = "默认"

    product_price = row["price"]
    is_free = product_price >= region_info["free_threshold"]

    return {
        "product_name": row["name"],
        "shipping_cost": 0 if is_free else region_info["cost"],
        "free_shipping_threshold": region_info["free_threshold"],
        "estimated_days": region_info["days"],
        "is_free": is_free,
        "region": region,
        "tip": (
            f"已满{region_info['free_threshold']}元包邮！" if is_free
            else f"还差{region_info['free_threshold'] - product_price:.0f}元即可包邮，再加一件？"
        ),
    }
