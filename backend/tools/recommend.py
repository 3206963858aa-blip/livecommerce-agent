"""
Product recommendation tool.
"""
from __future__ import annotations
import json
from typing import Optional
from ..database import get_connection


def recommend_products(
    user_tags: Optional[list[str]] = None,
    budget: Optional[float] = None,
    category: Optional[str] = None,
    session_id: Optional[int] = None,
) -> dict:
    """
    Recommend products based on user profile and preferences.

    Args:
        user_tags: User tags like age, gender, preferences
        budget: Maximum budget
        category: Filter by category
        session_id: Optional session context (for available products)

    Returns:
        dict with recommended product list and match reasons
    """
    user_tags = user_tags or []

    with get_connection() as conn:
        query = "SELECT * FROM products WHERE stock > 0"
        params = []

        if category:
            query += " AND category = ?"
            params.append(category)

        if session_id:
            session = conn.execute(
                "SELECT product_ids FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if session:
                pids = json.loads(session["product_ids"])
                if pids:
                    placeholders = ",".join("?" * len(pids))
                    query += f" AND id IN ({placeholders})"
                    params.extend(pids)

        rows = conn.execute(query, params).fetchall()

    products = []
    for row in rows:
        p = dict(row)
        p["selling_points"] = json.loads(p.get("selling_points", "[]"))
        p["discount_rule"] = json.loads(p.get("discount_rule", "{}"))
        p["target_audience"] = json.loads(p.get("target_audience", "[]"))
        products.append(p)

    # Filter by budget
    if budget:
        products = [p for p in products if p["price"] <= budget]

    # Sort by relevance score based on tag matching
    def relevance_score(p):
        score = 0
        audience_text = " ".join(p.get("target_audience", []))
        points_text = " ".join(p.get("selling_points", []))
        combined = audience_text + points_text + p["category"] + p["name"]

        for tag in user_tags:
            if tag in combined or tag in audience_text:
                score += 3
            if tag in points_text:
                score += 2

        return score

    products.sort(key=relevance_score, reverse=True)

    # Generate recommendations with match reasons
    recommendations = []
    for p in products[:5]:
        score = relevance_score(p)
        if score > 0:
            reason = f"基于您的标签「{', '.join(user_tags[:3])}」，{p['name']}的目标人群匹配度高"
        else:
            reason = f"热门{p['category']}品类推荐，性价比之选"

        recommendations.append({
            "id": p["id"],
            "name": p["name"],
            "price": p["price"],
            "original_price": p["original_price"],
            "category": p["category"],
            "stock": p["stock"],
            "selling_points": p["selling_points"][:3],
            "match_reason": reason,
        })

    return {"recommendations": recommendations}


def search_product(keyword: str, category: Optional[str] = None) -> dict:
    """
    Search products by keyword.

    Args:
        keyword: Search keyword
        category: Optional category filter

    Returns:
        dict with matching products
    """
    with get_connection() as conn:
        query = """
            SELECT * FROM products
            WHERE (name LIKE ? OR category LIKE ? OR selling_points LIKE ?)
        """
        like_kw = f"%{keyword}%"
        params = [like_kw, like_kw, like_kw]

        if category:
            query += " AND category = ?"
            params.append(category)

        rows = conn.execute(query, params).fetchall()

    products = []
    for row in rows:
        p = dict(row)
        p["selling_points"] = json.loads(p.get("selling_points", "[]"))
        p["discount_rule"] = json.loads(p.get("discount_rule", "{}"))
        p["target_audience"] = json.loads(p.get("target_audience", "[]"))
        products.append({
            "id": p["id"],
            "name": p["name"],
            "category": p["category"],
            "price": p["price"],
            "original_price": p["original_price"],
            "stock": p["stock"],
            "selling_points": p["selling_points"][:3],
        })

    return {"keyword": keyword, "results": products}
