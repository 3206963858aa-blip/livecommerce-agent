"""
Live Commerce Agent — FastAPI Backend
"""
import json
import os
import sys
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

# Ensure backend package is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database import init_database, get_connection
from backend.models import (
    Product, ProductCreate, ProductUpdate,
    Session, SessionCreate, SessionStatus,
    ChatMessage, ChatResponse,
    ScriptRequest, ScriptResponse,
    DiscountRequest, DiscountResult,
    InventoryRequest, InventoryResult,
    RecommendRequest, RecommendResult, RecommendResultItem,
    ShippingRequest, ShippingResult,
    ReviewReport, NextPlanResponse,
    OrchestratorInput, OrchestratorOutput,
)
from backend.tools import (
    calculate_discount,
    check_inventory,
    recommend_products,
    search_product,
    get_shipping_info,
    TOOL_DEFINITIONS,
)
from backend.agents import LiveCommerceOrchestrator
from backend.scripts.generator import ScriptGenerator
from backend.reports.reviewer import ReviewReporter

# ── App Setup ──

app = FastAPI(
    title="直播带货运营Agent",
    description="Multi-agent live commerce operations system",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global instances
orchestrator = LiveCommerceOrchestrator()
script_generator = ScriptGenerator()
review_reporter = ReviewReporter()


@app.on_event("startup")
async def startup():
    init_database()
    print("[Server] 直播带货运营Agent 已启动")


# ── Product Routes ──

@app.get("/api/products", response_model=list[Product])
def list_products(
    category: Optional[str] = Query(None, description="筛选品类"),
    keyword: Optional[str] = Query(None, description="搜索关键词"),
):
    """获取商品列表，支持品类筛选和关键词搜索"""
    with get_connection() as conn:
        query = "SELECT * FROM products WHERE 1=1"
        params = []

        if category:
            query += " AND category = ?"
            params.append(category)
        if keyword:
            query += " AND (name LIKE ? OR selling_points LIKE ?)"
            kw = f"%{keyword}%"
            params.extend([kw, kw])

        rows = conn.execute(query, params).fetchall()

    products = []
    for row in rows:
        p = dict(row)
        p["selling_points"] = json.loads(p.get("selling_points", "[]"))
        p["discount_rule"] = json.loads(p.get("discount_rule", "{}"))
        p["target_audience"] = json.loads(p.get("target_audience", "[]"))
        products.append(p)

    return products


@app.get("/api/products/{product_id}", response_model=Product)
def get_product(product_id: int):
    """获取单个商品详情"""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="商品不存在")

    p = dict(row)
    p["selling_points"] = json.loads(p.get("selling_points", "[]"))
    p["discount_rule"] = json.loads(p.get("discount_rule", "{}"))
    p["target_audience"] = json.loads(p.get("target_audience", "[]"))
    return p


@app.post("/api/products", response_model=Product)
def create_product(product: ProductCreate):
    """录入新商品"""
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO products
               (name, category, selling_points, price, original_price,
                discount_rule, stock, target_audience, precautions, image_url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                product.name,
                product.category,
                json.dumps(product.selling_points, ensure_ascii=False),
                product.price,
                product.original_price,
                json.dumps(product.discount_rule.model_dump(), ensure_ascii=False),
                product.stock,
                json.dumps(product.target_audience, ensure_ascii=False),
                product.precautions,
                product.image_url,
            ),
        )
        product_id = cursor.lastrowid

    return get_product(product_id)


@app.put("/api/products/{product_id}", response_model=Product)
def update_product(product_id: int, product: ProductUpdate):
    """更新商品信息"""
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="商品不存在")

        updates = {}
        for field, value in product.model_dump(exclude_unset=True).items():
            if value is not None:
                if field in ("selling_points", "target_audience"):
                    updates[field] = json.dumps(value, ensure_ascii=False)
                elif field == "discount_rule":
                    updates[field] = json.dumps(value.model_dump() if hasattr(value, 'model_dump') else value, ensure_ascii=False)
                else:
                    updates[field] = value

        if updates:
            updates["updated_at"] = datetime.now().isoformat()
            set_clause = ", ".join(f"{k} = ?" for k in updates)
            conn.execute(
                f"UPDATE products SET {set_clause} WHERE id = ?",
                list(updates.values()) + [product_id],
            )

    return get_product(product_id)


# ── Session Routes ──

@app.post("/api/sessions", response_model=Session)
def create_session(session: SessionCreate):
    """创建直播场次"""
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO sessions (title, product_ids, audience_profile, status)
               VALUES (?, ?, ?, 'pending')""",
            (
                session.title,
                json.dumps(session.product_ids),
                session.audience_profile,
            ),
        )
        session_id = cursor.lastrowid

        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()

    data = dict(row)
    data["product_ids"] = json.loads(data.get("product_ids", "[]"))
    return data


@app.get("/api/sessions", response_model=list[Session])
def list_sessions(status: Optional[str] = Query(None)):
    """获取直播场次列表"""
    with get_connection() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM sessions WHERE status = ? ORDER BY created_at DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM sessions ORDER BY created_at DESC"
            ).fetchall()

    sessions = []
    for row in rows:
        data = dict(row)
        data["product_ids"] = json.loads(data.get("product_ids", "[]"))
        sessions.append(data)
    return sessions


@app.get("/api/sessions/{session_id}", response_model=Session)
def get_session(session_id: int):
    """获取单个场次详情"""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="场次不存在")

    data = dict(row)
    data["product_ids"] = json.loads(data.get("product_ids", "[]"))
    return data


@app.post("/api/sessions/{session_id}/start")
def start_session(session_id: int):
    """开始直播，返回开场话术"""
    with get_connection() as conn:
        session = conn.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="场次不存在")

        conn.execute(
            "UPDATE sessions SET status = 'live', start_time = ? WHERE id = ?",
            (datetime.now().isoformat(), session_id),
        )

    session_data = dict(session)
    session_data["product_ids"] = json.loads(session_data.get("product_ids", "[]"))

    # Generate opening script
    try:
        result = orchestrator.process_script(
            session_id=session_id,
            script_type="开场",
            style="亲切自然",
        )
        opening_script = result.get("content", "")
    except Exception as e:
        # Fallback to template generator
        products = _get_session_products(session_data["product_ids"])
        opening_script = script_generator.generate("开场", products=products)

    return {
        "session_id": session_id,
        "status": "live",
        "opening_script": opening_script,
    }


@app.post("/api/sessions/{session_id}/end")
def end_session(session_id: int):
    """结束直播"""
    with get_connection() as conn:
        session = conn.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="场次不存在")

        conn.execute(
            "UPDATE sessions SET status = 'ended', end_time = ? WHERE id = ?",
            (datetime.now().isoformat(), session_id),
        )

    return {"session_id": session_id, "status": "ended", "message": "直播已结束"}


# ── Chat Route ──

@app.post("/api/sessions/{session_id}/chat")
def handle_chat(session_id: int, chat: ChatMessage):
    """处理弹幕消息，返回Agent回复"""
    # Validate session
    with get_connection() as conn:
        session = conn.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="场次不存在")

    # Process through orchestrator
    try:
        result = orchestrator.process_chat(
            session_id=session_id,
            message=chat.message,
            user_name=chat.user_name,
        )
    except Exception as e:
        # Fallback: direct tool calls with template response
        result = _fallback_chat_handler(session_id, chat.message, chat.user_name)

    # Get the last chat log ID
    with get_connection() as conn:
        last_chat = conn.execute(
            "SELECT id, timestamp FROM chat_logs WHERE session_id = ? ORDER BY id DESC LIMIT 1",
            (session_id,),
        ).fetchone()

    return {
        "id": last_chat["id"] if last_chat else 0,
        "session_id": session_id,
        "user_name": chat.user_name,
        "message": chat.message,
        "sentiment": result.get("sentiment", "中性"),
        "intent": result.get("objection", {}).get("objection_type", ""),
        "response": result.get("response", "收到您的消息，客服会尽快回复～"),
        "tool_calls": result.get("tool_calls", []),
        "is_objection": result.get("objection", {}).get("is_objection", False),
        "timestamp": last_chat["timestamp"] if last_chat else datetime.now().isoformat(),
        "agent_type": " | ".join(result.get("agent_trace", [])),
    }


# ── Script Route ──

@app.post("/api/sessions/{session_id}/script")
def generate_script(session_id: int, request: ScriptRequest):
    """生成直播话术"""
    try:
        result = orchestrator.process_script(
            session_id=session_id,
            script_type=request.script_type.value if hasattr(request.script_type, 'value') else request.script_type,
            product_id=request.product_id,
            style=request.style,
        )
        return {
            "script_type": request.script_type,
            "content": result.get("content", ""),
            "product_name": result.get("product_name"),
        }
    except Exception as e:
        # Fallback to template
        with get_connection() as conn:
            if request.product_id:
                row = conn.execute(
                    "SELECT * FROM products WHERE id = ?", (request.product_id,)
                ).fetchone()
                product = dict(row) if row else None
                if product:
                    product["selling_points"] = json.loads(product.get("selling_points", "[]"))
                    product["discount_rule"] = json.loads(product.get("discount_rule", "{}"))
                    product["target_audience"] = json.loads(product.get("target_audience", "[]"))
            else:
                product = None

            session = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            session_data = dict(session) if session else {}
            session_data["product_ids"] = json.loads(session_data.get("product_ids", "[]"))
            products = _get_session_products(session_data.get("product_ids", []))

        st = request.script_type.value if hasattr(request.script_type, 'value') else request.script_type
        content = script_generator.generate(st, product=product, products=products)

        return {
            "script_type": request.script_type,
            "content": content,
            "product_name": product["name"] if product else None,
        }


# ── Tool Routes ──

@app.post("/api/tools/discount", response_model=DiscountResult)
def api_calculate_discount(request: DiscountRequest):
    """计算优惠"""
    result = calculate_discount(
        product_id=request.product_id,
        quantity=request.quantity,
        coupon_code=request.coupon_code,
    )
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@app.post("/api/tools/inventory", response_model=InventoryResult)
def api_check_inventory(request: InventoryRequest):
    """查询库存"""
    result = check_inventory(product_id=request.product_id)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@app.post("/api/tools/recommend", response_model=RecommendResult)
def api_recommend(request: RecommendRequest):
    """推荐商品"""
    result = recommend_products(
        user_tags=request.user_tags,
        budget=request.budget,
        category=request.category,
    )
    return result


@app.post("/api/tools/shipping", response_model=ShippingResult)
def api_get_shipping(request: ShippingRequest):
    """查询物流"""
    result = get_shipping_info(
        product_id=request.product_id,
        region=request.region,
    )
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@app.get("/api/tools/search")
def api_search(
    keyword: str = Query(..., description="搜索关键词"),
    category: Optional[str] = Query(None, description="品类筛选"),
):
    """搜索商品"""
    return search_product(keyword=keyword, category=category)


# ── Logs Route ──

@app.get("/api/sessions/{session_id}/logs")
def get_session_logs(
    session_id: int,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    sentiment: Optional[str] = Query(None),
):
    """获取场次问答日志"""
    with get_connection() as conn:
        query = "SELECT * FROM chat_logs WHERE session_id = ?"
        params = [session_id]

        if sentiment:
            query += " AND sentiment = ?"
            params.append(sentiment)

        query += " ORDER BY timestamp DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        rows = conn.execute(query, params).fetchall()

    logs = []
    for row in rows:
        r = dict(row)
        r["tool_calls"] = json.loads(r.get("tool_calls", "[]"))
        logs.append(r)

    total = 0
    with get_connection() as conn:
        count_row = conn.execute(
            "SELECT COUNT(*) as cnt FROM chat_logs WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        total = count_row["cnt"] if count_row else 0

    return {"logs": logs, "total": total, "limit": limit, "offset": offset}


@app.get("/api/sessions/{session_id}/sentiment")
def get_sentiment_distribution(session_id: int):
    """获取弹幕情绪分布"""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT sentiment, COUNT(*) as cnt FROM chat_logs WHERE session_id = ? GROUP BY sentiment",
            (session_id,),
        ).fetchall()

    dist = {}
    for row in rows:
        dist[row["sentiment"]] = row["cnt"]

    total = sum(dist.values()) or 1
    return {
        "distribution": dist,
        "total": total,
        "percentages": {k: round(v / total * 100, 1) for k, v in dist.items()},
    }


# ── Report Routes ──

@app.get("/api/sessions/{session_id}/report")
def get_session_report(session_id: int):
    """生成或获取复盘报告"""
    # Check if report already exists
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM review_reports WHERE session_id = ?", (session_id,)
        ).fetchone()

    if existing:
        report = dict(existing)
        report["high_freq_questions"] = json.loads(report.get("high_freq_questions", "[]"))
        report["conversion_blockers"] = json.loads(report.get("conversion_blockers", "[]"))
        report["suggestions"] = json.loads(report.get("suggestions", "[]"))
        report["sentiment_distribution"] = json.loads(report.get("sentiment_distribution", "{}"))
        report["tool_call_stats"] = json.loads(report.get("tool_call_stats", "{}"))
        report["next_plan"] = json.loads(report.get("next_plan", "[]"))
        return report

    # Generate new report
    report = review_reporter.generate(session_id)
    if "error" in report:
        raise HTTPException(status_code=400, detail=report["error"])
    return report


@app.post("/api/sessions/{session_id}/next-plan")
def generate_next_plan(session_id: int):
    """生成下场排品建议"""
    report = review_reporter.generate(session_id)
    if "error" in report:
        raise HTTPException(status_code=400, detail=report["error"])

    next_plan = report.get("next_plan", [])
    return {
        "recommended_order": next_plan,
        "pacing_suggestions": "建议按「引流款→利润款→爆款→利润款→福利款」节奏排品，"
                            "开场15分钟用引流款聚集人气，中段主推利润款，每小时安排限时秒杀。",
        "reasoning": "基于弹幕情绪分析、库存状态和商品优惠力度综合排序",
    }


# ── Helper Functions ──

def _get_session_products(product_ids: list) -> list:
    """Get products for a session."""
    if not product_ids:
        with get_connection() as conn:
            rows = conn.execute("SELECT * FROM products").fetchall()
    else:
        placeholders = ",".join("?" * len(product_ids))
        with get_connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM products WHERE id IN ({placeholders})",
                product_ids,
            ).fetchall()

    products = []
    for row in rows:
        p = dict(row)
        p["selling_points"] = json.loads(p.get("selling_points", "[]"))
        p["discount_rule"] = json.loads(p.get("discount_rule", "{}"))
        p["target_audience"] = json.loads(p.get("target_audience", "[]"))
        products.append(p)
    return products


def _fallback_chat_handler(session_id: int, message: str, user_name: str) -> dict:
    """Fallback chat handler when LLM is unavailable."""
    from backend.tools import calculate_discount, check_inventory, recommend_products

    tool_calls = []
    response = ""
    sentiment = "中性"
    is_objection = False

    # Pattern matching for common questions
    msg_lower = message.lower()

    if any(kw in msg_lower for kw in ["优惠", "便宜", "多少钱", "价格", "打折", "券"]):
        # Try to extract product ID or use first product
        with get_connection() as conn:
            session = conn.execute(
                "SELECT product_ids FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            pids = json.loads(session["product_ids"]) if session else []
            pid = pids[0] if pids else 1

        result = calculate_discount(product_id=pid)
        tool_calls.append({"name": "calculate_discount", "arguments": {"product_id": pid}})
        response = (
            f"亲，{result.get('product_name', '该商品')}当前售价¥{result.get('unit_price', 0)}，"
            f"优惠后到手¥{result.get('final_price', 0)}，省了¥{result.get('saved', 0)}！"
        )
        sentiment = "感兴趣"

    elif any(kw in msg_lower for kw in ["库存", "还有吗", "卖完", "抢", "有货"]):
        with get_connection() as conn:
            session = conn.execute(
                "SELECT product_ids FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            pids = json.loads(session["product_ids"]) if session else []
            pid = pids[0] if pids else 1

        result = check_inventory(product_id=pid)
        tool_calls.append({"name": "check_inventory", "arguments": {"product_id": pid}})
        response = result.get("hint", "")
        sentiment = "中性"

    elif any(kw in msg_lower for kw in ["推荐", "适合", "哪个好", "选哪个"]):
        result = recommend_products(
            user_tags=["直播观众"],
            session_id=session_id,
        )
        tool_calls.append({"name": "recommend_products", "arguments": {"user_tags": ["直播观众"]}})
        recs = result.get("recommendations", [])
        if recs:
            response = "为您推荐：" + "、".join([r["name"] for r in recs[:3]])
        else:
            response = "亲，可以看看直播间正在介绍的商品哦，性价比都很高～"
        sentiment = "感兴趣"

    elif any(kw in msg_lower for kw in ["贵", "太贵", "便宜点", "砍价"]):
        response = (
            "亲，这个价格已经是直播间的专属优惠了哦～而且品质有保障，"
            "算下来每天的使用成本其实很低呢！喜欢的话别犹豫，库存有限哦～"
        )
        sentiment = "犹豫"
        is_objection = True

    elif any(kw in msg_lower for kw in ["退", "换", "售后", "保修", "坏了"]):
        response = (
            "亲，本店支持7天无理由退换，质量问题30天内包换，"
            "具体流程可以在订单页面申请售后，或联系店铺在线客服处理哦～"
        )
        sentiment = "质疑"

    elif any(kw in msg_lower for kw in ["假", "骗", "信", "真的吗"]):
        response = (
            "亲，我们是有正规资质的旗舰店，所有商品都是正品保障，"
            "支持验货，假一赔三。您可以放心购买～"
        )
        sentiment = "质疑"
        is_objection = True

    else:
        response = (
            f"感谢「{user_name}」的提问～关于这个问题，小助手建议您"
            f"可以看看商品详情页，或者关注主播的详细介绍哦～"
        )
        sentiment = "中性"

    # Log to database
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO chat_logs
               (session_id, user_name, message, sentiment, intent,
                agent_type, response, tool_calls, is_objection)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                user_name,
                message,
                sentiment,
                "价格异议" if is_objection and "贵" in msg_lower else "",
                "客服(Fallback)",
                response,
                json.dumps(tool_calls, ensure_ascii=False),
                1 if is_objection else 0,
            ),
        )

    return {
        "response": response,
        "sentiment": sentiment,
        "objection": {"is_objection": is_objection, "objection_type": "通用", "strategy": ""},
        "tool_calls": tool_calls,
        "agent_trace": ["客服(Fallback)"],
    }


# ── Auth Routes ──

@app.post("/api/auth/register")
def api_register(
    username: str = Query(..., description="用户名"),
    password: str = Query(..., description="密码"),
    role: str = Query("viewer", description="角色"),
):
    """用户注册"""
    from auth import register_user
    result = register_user(username, password, role)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@app.post("/api/auth/login")
def api_login(
    username: str = Query(..., description="用户名"),
    password: str = Query(..., description="密码"),
):
    """用户登录"""
    from auth import login_user
    result = login_user(username, password)
    if not result["success"]:
        raise HTTPException(status_code=401, detail=result["error"])
    return result


# ── Health Check ──

@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "直播带货运营Agent", "version": "1.0.0"}


# ── Run ──

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
