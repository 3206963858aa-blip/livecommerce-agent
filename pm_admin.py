import streamlit as st
import pandas as pd
import json
import os
import uuid
from order_store import get_all_products, get_order_stats, get_all_orders
from live_agent_core import (
    create_live_session, get_all_live_sessions, generate_review_report, get_session_barrage,
    LiveLogDB, BarrageEmotion, set_llm_config
)

# 页面基础配置
st.set_page_config(
    page_title="直播电商-产品经理管理后台",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 全局UI CSS
pm_css = """
<style>
*{font-family: "Microsoft YaHei", system-ui, sans-serif;}
.main .block-container {padding: 2rem 3rem; max-width: 100%;}
h1 {color:#0f52ba;border-left:7px solid #0f52ba;padding-left:14px;}
h2,h3 {color:#1f2937}
.card-wrap {
    border-radius:12px;box-shadow:0 2px 14px rgba(15,82,186,0.08);
    padding:1rem 1.2rem;margin-bottom:1rem;
    background:#fff;
}
.stButton>button {border-radius:8px;height:42px;font-weight:500;transition:0.2s;}
.stButton>button:hover {transform:translateY(-2px);box-shadow:0 4px 12px rgba(15,82,186,0.22);}
section[data-testid="stSidebar"] {background:#f0f6ff;}
hr {border:0;height:1px;background:linear-gradient(90deg,transparent,#0f52ba,transparent);margin:1.5rem 0;}
[data-testid="stMetric"] {background:#fff;padding:12px 16px;border-radius:10px;}
.stDataFrame {border-radius:10px;overflow:hidden;}
</style>
"""
st.markdown(pm_css, unsafe_allow_html=True)

# ── Auth Gate ──
from auth import check_auth, render_user_sidebar
check_auth()

# 侧边导航
with st.sidebar:
    st.header("📊 产品经理工作台")

    # ── User info ──
    render_user_sidebar()
    st.divider()

    # API Key 配置
    with st.expander("🔑 DeepSeek API Key 配置", expanded=False):
        api_key = st.text_input(
            "API Key",
            value="sk-675cf81fd6eb4007b89bb921969c781e",
            type="password",
            placeholder="sk-...",
            help="DeepSeek API Key 已预置，无需手动输入"
        )
        base_url = st.text_input(
            "Base URL",
            value="https://api.deepseek.com",
            placeholder="https://api.deepseek.com",
            help="DeepSeek API 地址，默认无需修改"
        )
        if st.button("💾 应用 API Key"):
            if api_key.strip():
                set_llm_config(api_key=api_key.strip(), base_url=base_url.strip())
                st.success("✅ DeepSeek API Key 已生效！")
            else:
                st.warning("请输入有效的 API Key")
        if not api_key:
            st.info("💡 复盘报告生成需要 DeepSeek API Key，[点击获取](https://platform.deepseek.com/api_keys)")

    st.divider()

    menu = st.radio("功能菜单", [
        "销售数据总览",
        "商品资料库管理",
        "新建直播场次&排品规划",
        "历史直播场次管理",
        "直播复盘报告查询",
        "全平台订单列表"
    ])
    st.divider()
    st.caption("主播直播操作台访问地址：http://localhost:8502")

# 1. 销售数据总览
if menu == "销售数据总览":
    st.title("直播带货销售数据看板")
    st.divider()
    stats = get_order_stats()
    c1,c2,c3 = st.columns(3)
    with c1:
        st.metric("累计订单总数", value=stats["total_orders"])
    with c2:
        st.metric("累计有效营收", value=f"${stats['total_revenue']}")
    with c3:
        st.metric("今日新增订单", value=stats["orders_today"])
    st.info("取消/退款订单不计入营收，数据同步主播端直播售卖库存")

# 2. 商品资料库管理（≥10款商品，可编辑）
elif menu == "商品资料库管理":
    st.title("全品类直播商品库维护")
    prods = get_all_products()
    df = pd.DataFrame(prods)
    st.dataframe(df[["product_id","product_name","live_tag","price","prime_price","stock","category"]], use_container_width=True)
    st.divider()
    st.subheader("商品详情查看（直播素材）")
    sel_pid = st.selectbox("选择商品", [p["product_id"]+" | "+p["product_name"] for p in prods])
    pid = sel_pid.split(" | ")[0]
    prod = [x for x in prods if x["product_id"] == pid][0]
    with st.expander("完整直播素材"):
        st.write(f"商品ID：{prod['product_id']}")
        st.write(f"直播标签：{prod['live_tag']}")
        st.write(f"原价：${prod['price']} | 直播间优惠价：${prod['prime_price']}")
        st.write(f"当前库存：{prod['stock']}")
        st.subheader("核心直播卖点")
        for s in prod["selling_points"]:
            st.markdown(f"- {s}")
        st.subheader("直播优惠规则")
        for r in prod["promotion_rule"]:
            st.markdown(f"- {r}")
        st.subheader("售后&注意事项")
        st.write(prod["notice"])

# 3. 新建直播场次+排品规划（给主播用）
elif menu == "新建直播场次&排品规划":
    st.title("创建直播场次，规划商品上架顺序")
    live_title = st.text_input("直播主题名称", value="Whole Foods 冷冻生鲜专场直播")
    pm_notes = st.text_area("产品经理备注（给主播参考）", placeholder="本场主推爆款冰淇淋，重点讲有机草莓优惠，库存不足及时下链接")
    all_prods = get_all_products()
    prod_options = {p["product_id"]: p["product_name"] for p in all_prods}
    selected_pids = st.multiselect("选择本场直播商品（调整上下顺序为直播排品节奏）", options=list(prod_options.keys()), format_func=lambda x: prod_options[x])
    if st.button("创建直播场次", type="primary"):
        session_id = f"LIVE{uuid.uuid4().hex[:12]}"
        create_live_session(session_id, live_title, selected_pids, pm_notes)
        st.success(f"直播创建成功！场次ID：{session_id}，主播可在8502操作台选择本场开播")

# 4. 历史直播场次管理
elif menu == "历史直播场次管理":
    st.title("所有历史直播场次记录")
    sessions = get_all_live_sessions()
    if not sessions:
        st.warning("暂无直播场次，请先新建直播")
    else:
        for s in sessions:
            with st.expander(f"{s['live_title']} | 开播时间：{s['start_time']}"):
                prod_name_list = []
                for pid in s["plan_product_list"]:
                    p = [x for x in get_all_products() if x["product_id"] == pid][0]
                    prod_name_list.append(p["product_name"])
                st.write("本场排品顺序：", " → ".join(prod_name_list))
                st.write("产品经理备注：", s["pm_notes"])
                barrage_list = get_session_barrage(s["session_id"])
                st.write(f"本场弹幕总量：{len(barrage_list)}")
                if st.button("生成本场复盘报告", key=f"rep_{s['session_id']}"):
                    rep = generate_review_report(s["session_id"])
                    st.success("复盘报告生成完成，前往复盘页面查看")

# 5. 直播复盘报告查询
elif menu == "直播复盘报告查询":
    st.title("直播销售复盘报告库")
    sessions = get_all_live_sessions()
    if sessions:
        sel_session = st.selectbox("选择直播场次", [s["session_id"] + " | " + s["live_title"] for s in sessions])
        sid = sel_session.split(" | ")[0]
        rep_data = generate_review_report(sid)
        st.markdown('<div class="card-wrap">', unsafe_allow_html=True)
        st.subheader("本场基础数据")
        st.write(f"弹幕总数：{rep_data['barrage_count']}")
        st.write(f"工具调用次数：{rep_data['tool_call_count']}")
        st.subheader("Top5高频观众问题")
        for q in rep_data["hot_questions"]:
            st.markdown(f"- {q}")
        st.subheader("完整复盘分析报告")
        st.write(rep_data["report_text"])
        st.markdown('</div>', unsafe_allow_html=True)
    else:
        st.warning("暂无直播场次，请先创建直播")

# 6. 全平台订单列表
elif menu == "全平台订单列表":
    st.title("全平台用户订单管理")
    limit = st.slider("展示条数", min_value=10, max_value=200, value=50, step=10)
    all_orders = get_all_orders(limit)
    table_data = []
    for o in all_orders:
        table_data.append({
            "订单ID": o["id"],
            "订单号": o["order_no"],
            "用户ID": o["user_id"],
            "订单状态": o["status"],
            "实付金额": f"${o['total_amount']}",
            "下单时间": o["created_at"],
            "商品件数": len(o["items"])
        })
    df = pd.DataFrame(table_data)
    st.dataframe(df, use_container_width=True, height=600)
