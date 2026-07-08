"""
Inventory checking tool.
"""
import json
from ..database import get_connection


def check_inventory(product_id: int) -> dict:
    """
    Check real-time inventory for a product.

    Args:
        product_id: Product ID

    Returns:
        dict with stock count and status
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, name, stock FROM products WHERE id = ?", (product_id,)
        ).fetchone()

    if not row:
        return {"error": f"商品ID {product_id} 不存在"}

    stock = row["stock"]

    if stock > 300:
        status = "充足"
        hint = "库存充足，请放心下单！"
    elif stock > 0:
        status = "紧张"
        hint = f"库存紧张，仅剩{stock}件，手慢就没了！"
    else:
        status = "售罄"
        hint = "抱歉，该商品已售罄。点击关注，到货第一时间通知您！"

    return {
        "product_name": row["name"],
        "stock": stock,
        "status": status,
        "hint": hint,
    }
