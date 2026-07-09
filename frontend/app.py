"""
Live Commerce Agent — Streamlit Frontend
"""
import streamlit as st
import requests
import json
import time
import random
from datetime import datetime
from collections import Counter

# ── Page Config ──

st.set_page_config(
    page_title="直播带货运营Agent",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Auth ──

from auth import check_auth, render_user_sidebar
check_auth()

# ── Constants ──

API_BASE = "http://127.0.0.1:8001"

SCRIPT_TYPES = ["开场", "产品介绍", "促销提醒", "互动提问", "收尾"]
STYLE_OPTIONS = ["亲切自然", "专业高效", "活泼热情", "耐心细致"]

# ── Sidebar ──

st.sidebar.title("🎬 直播带货运营Agent")

# ── User info ──
render_user_sidebar()
st.sidebar.markdown("---")

# API connection check
try:
    resp = requests.get(f"{API_BASE}/api/health", timeout=2)
    if resp.status_code == 200:
        st.sidebar.success("✅ 后端服务已连接")
    else:
        st.sidebar.warning("⚠️ 后端服务异常")
except requests.exceptions.ConnectionError:
    st.sidebar.error("❌ 后端服务未启动")
    st.sidebar.info("请先运行: `python -m backend.main`")

st.sidebar.markdown("---")
tab = st.sidebar.radio(
    "导航",
    ["📦 商品管理", "🎬 直播模拟", "📊 复盘报告", "⚙️ 设置"],
)

# ── Helper Functions ──

def api_get(path, params=None):
    try:
        resp = requests.get(f"{API_BASE}{path}", params=params, timeout=10)
        return resp.json() if resp.ok else None
    except Exception as e:
        st.error(f"API请求失败: {e}")
        return None

def api_post(path, data=None):
    try:
        resp = requests.post(f"{API_BASE}{path}", json=data, timeout=30)
        return resp.json() if resp.ok else None
    except Exception as e:
        st.error(f"API请求失败: {e}")
        return None


# ═══════════════════════════════════════════════════════
# Tab 1: Product Management
# ═══════════════════════════════════════════════════════

if tab == "📦 商品管理":
    st.title("📦 商品管理")
    st.markdown("管理直播间商品，支持查看、添加、搜索和库存监控")

    # Filters
    col1, col2, col3 = st.columns(3)
    with col1:
        category_filter = st.selectbox(
            "品类筛选",
            ["全部", "美妆", "食品", "数码", "家居", "服饰"],
        )
    with col2:
        keyword = st.text_input("搜索商品", placeholder="输入名称或关键词...")
    with col3:
        sort_by = st.selectbox("排序", ["默认", "价格从低到高", "价格从高到低", "库存从少到多"])

    # Fetch products
    params = {}
    if category_filter != "全部":
        params["category"] = category_filter
    if keyword:
        params["keyword"] = keyword

    products = api_get("/api/products", params=params) or []

    # Sort
    if sort_by == "价格从低到高":
        products.sort(key=lambda p: p.get("price", 0))
    elif sort_by == "价格从高到低":
        products.sort(key=lambda p: p.get("price", 0), reverse=True)
    elif sort_by == "库存从少到多":
        products.sort(key=lambda p: p.get("stock", 0))

    # Stats row
    if products:
        total_stock = sum(p.get("stock", 0) for p in products)
        low_stock = sum(1 for p in products if 0 < p.get("stock", 0) <= 100)
        sold_out = sum(1 for p in products if p.get("stock", 0) == 0)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("商品总数", len(products))
        c2.metric("总库存", total_stock)
        c3.metric("库存紧张(≤100)", low_stock, delta_color="inverse")
        c4.metric("已售罄", sold_out, delta_color="inverse")

    st.markdown("---")

    # Product cards
    if products:
        cols_per_row = 3
        for i in range(0, len(products), cols_per_row):
            cols = st.columns(cols_per_row)
            for j, col in enumerate(cols):
                idx = i + j
                if idx >= len(products):
                    break
                p = products[idx]

                with col:
                    stock_status = "🟢 充足" if p["stock"] > 300 else ("🟡 紧张" if p["stock"] > 0 else "🔴 售罄")
                    original = p.get("original_price", p["price"])
                    discount = f"¥{original - p['price']:.0f}" if original > p["price"] else ""

                    with st.container(border=True):
                        st.markdown(f"### {p['name']}")
                        st.caption(f"{p['category']} | {stock_status} | 库存: {p['stock']}")

                        # Price display
                        price_col, orig_col = st.columns(2)
                        price_col.metric("售价", f"¥{p['price']}")
                        if original > p["price"]:
                            orig_col.metric("原价", f"¥{original}", delta=f"-¥{discount}")

                        # Selling points
                        points = p.get("selling_points", [])
                        if points:
                            st.markdown("**卖点**:")
                            for pt in points[:3]:
                                st.markdown(f"• {pt}")

                        # Precautions
                        if p.get("precautions"):
                            with st.expander("⚠️ 注意事项"):
                                st.info(p["precautions"])

                        # Discount rule
                        rule = p.get("discount_rule", {})
                        if rule:
                            with st.expander("🏷️ 优惠规则"):
                                st.json(rule)

    else:
        st.info("暂无商品数据，请先启动后端服务并初始化数据库。")

    # Add product form
    st.markdown("---")
    with st.expander("➕ 添加新商品", expanded=False):
        with st.form("add_product"):
            col_a, col_b = st.columns(2)
            with col_a:
                name = st.text_input("商品名称")
                category = st.selectbox("品类", ["美妆", "食品", "数码", "家居", "服饰"])
                price = st.number_input("售价(¥)", min_value=0.0, step=0.01)
                original_price = st.number_input("原价(¥)", min_value=0.0, step=0.01)
                stock = st.number_input("库存", min_value=0, step=1)
            with col_b:
                selling_points = st.text_area("卖点(每行一个)")
                target_audience = st.text_area("目标人群(每行一个)")
                precautions = st.text_area("注意事项")
                image_url = st.text_input("图片URL")

            submitted = st.form_submit_button("确认添加")
            if submitted and name:
                sp_list = [s.strip() for s in selling_points.split("\n") if s.strip()]
                ta_list = [s.strip() for s in target_audience.split("\n") if s.strip()]

                result = api_post("/api/products", {
                    "name": name,
                    "category": category,
                    "selling_points": sp_list,
                    "price": price,
                    "original_price": original_price,
                    "discount_rule": {"type": "满减", "threshold": 200, "reduce": 30, "coupons": []},
                    "stock": stock,
                    "target_audience": ta_list,
                    "precautions": precautions,
                    "image_url": image_url,
                })
                if result:
                    st.success(f"✅ 商品「{name}」添加成功！")
                    st.rerun()


# ═══════════════════════════════════════════════════════
# Tab 2: Live Session Simulator
# ═══════════════════════════════════════════════════════

elif tab == "🎬 直播模拟":
    st.title("🎬 直播模拟")
    st.markdown("模拟直播间运营：创建场次 → 生成话术 → 弹幕互动 → 现场管理")

    # Session initialization
    if "live_session_id" not in st.session_state:
        st.session_state.live_session_id = None
    if "live_status" not in st.session_state:
        st.session_state.live_status = None
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    if "current_product_idx" not in st.session_state:
        st.session_state.current_product_idx = 0

    # Session setup
    if not st.session_state.live_session_id:
        st.markdown("### 创建直播场次")

        # Preload products
        all_products = api_get("/api/products") or []

        col1, col2 = st.columns(2)
        with col1:
            session_title = st.text_input("直播标题", "晓涵的精选好物专场")
            audience = st.selectbox("目标观众画像", ["通用观众", "精致白领", "学生党", "宝妈", "银发族", "数码极客"])

        with col2:
            product_options = {p["name"]: p["id"] for p in all_products}
            selected_names = st.multiselect(
                "本场商品(不选则全部)",
                list(product_options.keys()),
            )
            style = st.selectbox("话术风格", STYLE_OPTIONS)

        if st.button("🚀 开始直播", type="primary", use_container_width=True):
            if not session_title:
                st.error("请输入直播标题")
            else:
                selected_ids = [product_options[n] for n in selected_names] if selected_names else []
                result = api_post("/api/sessions", {
                    "title": session_title,
                    "product_ids": selected_ids,
                    "audience_profile": audience,
                })
                if result:
                    session_id = result["id"]
                    # Start session
                    start_result = api_post(f"/api/sessions/{session_id}/start")
                    if start_result:
                        st.session_state.live_session_id = session_id
                        st.session_state.live_status = "live"
                        st.session_state.chat_history = []
                        st.session_state.current_product_idx = 0
                        st.session_state.audience = audience
                        st.session_state.style = style
                        st.session_state.start_time = time.time()
                        st.rerun()

    # Live session active
    else:
        session_id = st.session_state.live_session_id

        # Header bar
        header_col1, header_col2, header_col3, header_col4 = st.columns([3, 1, 1, 1])
        elapsed = time.time() - st.session_state.get("start_time", time.time())
        header_col1.markdown(f"### 🔴 直播中 | {elapsed//60:.0f}分{elapsed%60:.0f}秒")
        header_col2.metric("弹幕数", len(st.session_state.chat_history))
        header_col3.metric("当前商品", f"#{st.session_state.current_product_idx + 1}")

        if header_col4.button("⏹️ 结束直播", type="secondary"):
            api_post(f"/api/sessions/{session_id}/end")
            st.session_state.live_session_id = None
            st.session_state.live_status = None
            st.rerun()

        st.markdown("---")

        # Main layout: Script Panel (left) + Chat Panel (right)
        left, right = st.columns([1, 1])

        # ── Left: Script Panel ──
        with left:
            st.markdown("### 📝 话术面板")

            script_col1, script_col2 = st.columns(2)
            with script_col1:
                script_type = st.selectbox("话术类型", SCRIPT_TYPES, key="script_type")
            with script_col2:
                product_id_for_script = None
                if script_type in ["产品介绍", "促销提醒"]:
                    session_products = api_get("/api/products") or []
                    # Filter to session products
                    session_info = api_get(f"/api/sessions/{session_id}")
                    if session_info:
                        pid_list = session_info.get("product_ids", [])
                        session_products = [p for p in session_products if p["id"] in pid_list]
                    if session_products:
                        prod_names = {p["name"]: p["id"] for p in session_products}
                        selected_prod = st.selectbox("选择商品", list(prod_names.keys()))
                        product_id_for_script = prod_names.get(selected_prod)

            if st.button("🎤 生成话术", use_container_width=True):
                with st.spinner("生成中..."):
                    script_result = api_post(f"/api/sessions/{session_id}/script", {
                        "session_id": session_id,
                        "script_type": script_type,
                        "product_id": product_id_for_script,
                        "audience_profile": st.session_state.get("audience", ""),
                        "style": st.session_state.get("style", "亲切自然"),
                    })
                    if script_result:
                        st.session_state.generated_script = script_result.get("content", "")
                        st.success("✅ 话术已生成")

            # Display generated script
            if "generated_script" in st.session_state:
                with st.container(border=True):
                    st.markdown(f"**{script_type}话术**")
                    st.markdown(st.session_state.generated_script)

            # Quick action buttons
            st.markdown("---")
            st.markdown("**快捷操作**")
            qc1, qc2 = st.columns(2)
            with qc1:
                if st.button("⏭️ 下一个商品", use_container_width=True):
                    st.session_state.current_product_idx += 1
                    st.rerun()
            with qc2:
                if st.button("🎯 场控分析", use_container_width=True):
                    with st.spinner("分析中..."):
                        fc_result = api_post(f"/api/sessions/{session_id}/script", {
                            "session_id": session_id,
                            "script_type": "互动提问",
                            "style": st.session_state.get("style", "亲切自然"),
                        })
                        if fc_result:
                            st.session_state.generated_script = fc_result.get("content", "")

        # ── Right: Chat Panel ──
        with right:
            st.markdown("### 💬 弹幕互动")

            # Chat input
            chat_col1, chat_col2 = st.columns([3, 1])
            with chat_col1:
                user_msg = st.text_input("", placeholder="输入弹幕问题...", key="chat_input", label_visibility="collapsed")
            with chat_col2:
                send = st.button("发送 📤", use_container_width=True)

            # Quick bullet chats (simulated)
            st.caption("⚡ 模拟弹幕快捷发送：")

            # Load bullet chats from data
            try:
                import os
                data_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
                with open(os.path.join(data_dir, "bullet_chats.json"), "r", encoding="utf-8") as f:
                    bullet_chats = json.load(f)
            except Exception:
                bullet_chats = []

            # Show random quick chats
            quick_cols = st.columns(3)
            for i, col in enumerate(quick_cols):
                if bullet_chats:
                    sample = random.sample(bullet_chats, min(3, len(bullet_chats)))
                    for chat in sample:
                        if col.button(
                            f"💬 {chat['message'][:25]}...",
                            key=f"qc_{i}_{chat['id']}",
                            use_container_width=True,
                        ):
                            user_msg = chat["message"]

            # Auto-simulate button
            st.markdown("---")
            if st.button("🤖 自动模拟弹幕(10条)", use_container_width=True):
                if bullet_chats:
                    samples = random.sample(bullet_chats, min(10, len(bullet_chats)))
                    progress = st.progress(0)
                    for i, chat in enumerate(samples):
                        with st.spinner(f"处理: {chat['message'][:30]}..."):
                            api_post(f"/api/sessions/{session_id}/chat", {
                                "session_id": session_id,
                                "user_name": chat["user"],
                                "message": chat["message"],
                            })
                        progress.progress((i + 1) / len(samples))
                        time.sleep(0.3)
                    st.success(f"✅ 已模拟 {len(samples)} 条弹幕")
                    st.rerun()

            # Process single message
            if send and user_msg:
                with st.spinner("Agent处理中..."):
                    result = api_post(f"/api/sessions/{session_id}/chat", {
                        "session_id": session_id,
                        "user_name": "观众",
                        "message": user_msg,
                    })
                    if result:
                        st.session_state.chat_history.append(result)

            # Send simulated chat from quick buttons
            if "user_msg_quick" in locals() and user_msg:
                with st.spinner("Agent处理中..."):
                    result = api_post(f"/api/sessions/{session_id}/chat", {
                        "session_id": session_id,
                        "user_name": "观众",
                        "message": user_msg,
                    })
                    if result:
                        st.session_state.chat_history.append(result)

        # ── Chat History Display ──
        st.markdown("---")
        st.markdown("### 📜 互动记录")

        if st.session_state.chat_history:
            for chat in reversed(st.session_state.chat_history[-50:]):
                sentiment_emoji = {
                    "感兴趣": "🟢", "犹豫": "🟡", "质疑": "🟠",
                    "投诉": "🔴", "中性": "⚪",
                }
                emoji = sentiment_emoji.get(chat.get("sentiment", "中性"), "⚪")

                with st.container(border=True):
                    msg_col, resp_col = st.columns([1, 2])
                    with msg_col:
                        st.markdown(f"**{chat.get('user_name', '观众')}** {emoji}")
                        st.markdown(f"_{chat.get('message', '')}_")
                        if chat.get("tool_calls"):
                            for tc in chat["tool_calls"]:
                                st.caption(f"🔧 {tc.get('name', 'tool')}")
                    with resp_col:
                        st.markdown(f"🤖 **{chat.get('agent_type', 'Agent')}**:")
                        st.info(chat.get("response", ""))
        else:
            st.info("暂无互动记录。发送弹幕或使用自动模拟功能开始互动。")


# ═══════════════════════════════════════════════════════
# Tab 3: Review Reports
# ═══════════════════════════════════════════════════════

elif tab == "📊 复盘报告":
    st.title("📊 直播复盘报告")

    # Session selector
    sessions = api_get("/api/sessions") or []
    ended_sessions = [s for s in sessions if s.get("status") == "ended"]

    if not ended_sessions:
        st.warning("暂无已结束的直播场次。请先在「直播模拟」中创建并结束一场直播。")
    else:
        session_options = {f"{s['title']} (ID:{s['id']})": s["id"] for s in ended_sessions}
        selected = st.selectbox("选择场次", list(session_options.keys()))

        if selected and st.button("📊 生成/查看复盘报告", type="primary"):
            session_id = session_options[selected]
            with st.spinner("正在生成复盘报告..."):
                report = api_get(f"/api/sessions/{session_id}/report")

            if report:
                # Session overview
                st.markdown("---")
                st.markdown("## 📋 基本概况")

                ov1, ov2, ov3, ov4 = st.columns(4)
                ov1.metric("弹幕总数", report.get("total_chats", 0))
                ov2.metric("工具调用", report.get("tool_call_stats", {}).get("total_calls", 0))
                ov3.metric("成功率", f"{report.get('tool_call_stats', {}).get('success_rate', 100)}%")

                # Sentiment
                sentiments = report.get("sentiment_distribution", {})
                total_s = sum(sentiments.values()) or 1
                interest_pct = sentiments.get("感兴趣", 0) / total_s * 100
                ov4.metric("感兴趣占比", f"{interest_pct:.1f}%")

                # Sentiment Chart
                st.markdown("---")
                st.markdown("## 😊 弹幕情绪分析")

                if sentiments:
                    import plotly.graph_objects as go
                    fig = go.Figure(data=[
                        go.Bar(
                            x=list(sentiments.keys()),
                            y=list(sentiments.values()),
                            marker_color=["#2ecc71", "#f39c12", "#e74c3c", "#c0392b", "#95a5a6"],
                            text=list(sentiments.values()),
                            textposition="auto",
                        )
                    ])
                    fig.update_layout(
                        title="情绪分布",
                        xaxis_title="情绪类型",
                        yaxis_title="数量",
                        height=350,
                    )
                    st.plotly_chart(fig, use_container_width=True)

                # High freq questions
                st.markdown("---")
                st.markdown("## 🔝 高频问题 TOP 10")

                questions = report.get("high_freq_questions", [])
                if questions:
                    q_data = []
                    for q in questions[:10]:
                        q_data.append({
                            "类别": q["category"],
                            "次数": q["count"],
                            "占比": f"{q.get('percentage', 0)}%",
                            "示例": q.get("examples", [""])[0][:50] if q.get("examples") else "",
                        })

                    st.dataframe(q_data, use_container_width=True, hide_index=True)
                else:
                    st.info("暂无足够数据生成高频问题分析")

                # Conversion blockers
                st.markdown("---")
                st.markdown("## 🚧 转化阻碍分析")

                blockers = report.get("conversion_blockers", [])
                if blockers:
                    for b in blockers:
                        severity_color = "🔴" if b["severity"] == "高" else ("🟡" if b["severity"] == "中" else "🟢")
                        with st.expander(f"{severity_color} {b['type']}（{b['severity']}）— {b.get('evidence_count', 0)}条相关"):
                            st.markdown(f"**建议**: {b.get('suggestion', '')}")
                            examples = b.get("examples", [])
                            if examples:
                                st.markdown("**典型弹幕**:")
                                for ex in examples:
                                    st.markdown(f"> 「{ex}」")
                else:
                    st.success("✅ 未发现明显转化阻碍")

                # Suggestions
                st.markdown("---")
                st.markdown("## 💡 优化建议")

                suggestions = report.get("suggestions", [])
                if suggestions:
                    for s in suggestions:
                        priority_icon = "🔴" if s["priority"] == "高" else ("🟡" if s["priority"] == "中" else "🟢")
                        with st.expander(f"{priority_icon} {s['area']}"):
                            st.markdown(s.get("detail", ""))
                            for action in s.get("actions", []):
                                st.markdown(f"- {action}")

                # Next plan
                st.markdown("---")
                st.markdown("## 📋 下期排品建议")

                next_plan = report.get("next_plan", [])
                if next_plan:
                    plan_data = []
                    for item in next_plan:
                        plan_data.append({
                            "顺序": item.get("recommended_position", ""),
                            "商品": item.get("name", ""),
                            "品类": item.get("category", ""),
                            "价格": f"¥{item.get('price', 0)}",
                            "库存": item.get("stock", 0),
                            "推荐分": item.get("score", 0),
                        })
                    st.dataframe(plan_data, use_container_width=True, hide_index=True)

                # Full report download
                st.markdown("---")
                full = report.get("full_report", "")
                if full:
                    st.download_button(
                        "📥 下载完整复盘报告(Markdown)",
                        data=full,
                        file_name=f"review_report_{session_id}_{datetime.now().strftime('%Y%m%d')}.md",
                        mime="text/markdown",
                    )

                    with st.expander("📄 预览完整报告"):
                        st.markdown(full)


# ═══════════════════════════════════════════════════════
# Tab 4: Settings
# ═══════════════════════════════════════════════════════

elif tab == "⚙️ 设置":
    st.title("⚙️ 系统设置")

    st.markdown("### 🔑 API 配置")
    st.markdown("配置 LLM API 连接参数（OpenAI-compatible）")

    import os

    current_key = os.getenv("OPENAI_API_KEY", "sk-placeholder")
    current_base = os.getenv("OPENAI_BASE_URL", "")
    current_model = os.getenv("LLM_MODEL", "gpt-4o-mini")

    api_key = st.text_input("API Key", value=current_key, type="password")
    api_base = st.text_input("API Base URL（可选，留空使用默认）", value=current_base)
    model = st.text_input("模型名称", value=current_model)

    if st.button("💾 保存配置"):
        os.environ["OPENAI_API_KEY"] = api_key
        if api_base:
            os.environ["OPENAI_BASE_URL"] = api_base
        os.environ["LLM_MODEL"] = model
        st.success("✅ 配置已保存（当前会话有效）")
        st.info("注意：配置仅对当前进程有效，重启后需重新设置。建议在启动前设置环境变量。")

    st.markdown("---")
    st.markdown("### 📦 数据管理")

    data_col1, data_col2, data_col3 = st.columns(3)

    with data_col1:
        if st.button("🔄 重新初始化数据库", use_container_width=True):
            from backend.database import init_database
            init_database()
            st.success("✅ 数据库已重新初始化")

    with data_col2:
        if st.button("📊 查看数据库统计", use_container_width=True):
            from backend.database import get_connection
            with get_connection() as conn:
                products_cnt = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
                sessions_cnt = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
                chats_cnt = conn.execute("SELECT COUNT(*) FROM chat_logs").fetchone()[0]
                tools_cnt = conn.execute("SELECT COUNT(*) FROM tool_call_logs").fetchone()[0]
                reports_cnt = conn.execute("SELECT COUNT(*) FROM review_reports").fetchone()[0]

            st.metric("商品数", products_cnt)
            st.metric("场次数", sessions_cnt)
            st.metric("弹幕日志", chats_cnt)
            st.metric("工具调用", tools_cnt)
            st.metric("复盘报告", reports_cnt)

    with data_col3:
        if st.button("🗑️ 清空测试数据", use_container_width=True):
            from backend.database import get_connection
            with get_connection() as conn:
                conn.execute("DELETE FROM chat_logs")
                conn.execute("DELETE FROM tool_call_logs")
                conn.execute("DELETE FROM review_reports")
                conn.execute("DELETE FROM sessions")
            st.success("✅ 测试数据已清空（商品保留）")

    st.markdown("---")
    st.markdown("### 🛠️ 工具测试")

    st.markdown("直接测试后端工具函数（无需LLM）：")

    test_tool = st.selectbox("选择工具", ["calculate_discount", "check_inventory", "recommend_products", "search_product", "get_shipping_info"])

    if test_tool == "calculate_discount":
        products = api_get("/api/products") or []
        pid = st.selectbox("商品", [f"{p['name']} (ID:{p['id']})" for p in products]) if products else None
        qty = st.number_input("数量", min_value=1, value=1)
        coupon = st.text_input("优惠券代码(可选)", placeholder="如: TECH50")

        if st.button("计算") and pid:
            product_id = int(pid.split("ID:")[1].rstrip(")"))
            result = api_post("/api/tools/discount", {
                "product_id": product_id,
                "quantity": qty,
                "coupon_code": coupon or None,
            })
            if result:
                st.success(f"原价: ¥{result['original_total']} → 到手价: ¥{result['final_price']} | 省了: ¥{result['saved']}")
                for d in result.get("discount_detail", []):
                    st.caption(f"• {d['description']}: -¥{d['amount']}")

    elif test_tool == "check_inventory":
        products = api_get("/api/products") or []
        pid = st.selectbox("商品", [f"{p['name']} (ID:{p['id']})" for p in products]) if products else None
        if st.button("查询") and pid:
            product_id = int(pid.split("ID:")[1].rstrip(")"))
            result = api_post("/api/tools/inventory", {"product_id": product_id})
            if result:
                status_icon = {"充足": "🟢", "紧张": "🟡", "售罄": "🔴"}
                st.metric("库存", result['stock'])
                st.markdown(f"{status_icon.get(result['status'], '')} {result['status']}: {result.get('hint', '')}")

    elif test_tool == "recommend_products":
        tags = st.text_input("用户标签(逗号分隔)", "25岁,女性,护肤")
        budget = st.number_input("预算", value=500.0)
        category = st.selectbox("品类", ["全部", "美妆", "食品", "数码", "家居", "服饰"])
        if st.button("推荐"):
            result = api_post("/api/tools/recommend", {
                "user_tags": [t.strip() for t in tags.split(",")],
                "budget": budget,
                "category": category if category != "全部" else None,
            })
            if result:
                for r in result.get("recommendations", []):
                    st.markdown(f"**{r['name']}** - ¥{r['price']} | {r['match_reason']}")

    elif test_tool == "get_shipping_info":
        products = api_get("/api/products") or []
        pid = st.selectbox("商品", [f"{p['name']} (ID:{p['id']})" for p in products]) if products else None
        region = st.text_input("地区", "北京")
        if st.button("查询") and pid:
            product_id = int(pid.split("ID:")[1].rstrip(")"))
            result = api_post("/api/tools/shipping", {"product_id": product_id, "region": region})
            if result:
                st.metric("运费", f"¥{result['shipping_cost']}" if not result['is_free'] else "包邮")
                st.metric("预计时效", result['estimated_days'])
                st.info(result.get('tip', ''))

    st.markdown("---")
    st.markdown("### 📖 系统信息")
    st.json({
        "系统": "直播带货运营Agent v1.0.0",
        "后端": "FastAPI",
        "前端": "Streamlit",
        "数据库": "SQLite",
        "多Agent协作": "主播 + 场控 + 客服 + 合规审查",
        "支持工具": ["优惠计算", "库存查询", "商品推荐", "商品搜索", "物流查询"],
        "情绪分类": ["感兴趣", "犹豫", "质疑", "投诉", "中性"],
        "话术类型": SCRIPT_TYPES,
        "话术风格": STYLE_OPTIONS,
    })


# ── Footer ──
st.sidebar.markdown("---")
st.sidebar.caption("直播带货运营Agent v1.0.0")
st.sidebar.caption("Multi-Agent Live Commerce System")
