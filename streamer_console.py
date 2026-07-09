import streamlit as st
import json
import os
import time
import random
from live_agent_core import (
    get_all_live_sessions, live_graph, BarrageEmotion, add_barrage_log,
    set_llm_config, get_simple_reply
)
from order_store import get_all_products

# 页面配置
st.set_page_config(
    page_title="主播直播操作台",
    page_icon="🎙️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 主播操作台UI样式
streamer_css = """
<style>
*{font-family: "Microsoft YaHei", system-ui, sans-serif;}
.main .block-container {padding: 1.5rem 2rem;}
.live-card {
    background:#fff;
    border-radius:12px;
    box-shadow:0 1px 10px rgba(0,0,0,0.1);
    padding:16px;
    margin-bottom:16px;
}
.compliance-safe {border:2px solid #36c961;}
.compliance-risk {border:2px solid #ff4d4f;}
.streamer-output {background:#e6f7ff;padding:12px;border-radius:8px;white-space:pre-wrap;}
.field-output {background:#fff7e6;padding:12px;border-radius:8px;white-space:pre-wrap;}
.customer-output {background:#f0f2f5;padding:12px;border-radius:8px;white-space:pre-wrap;}
.barrage-item {background:#fafafa;padding:8px;border-radius:6px;margin:4px 0;}
hr {border-top:1px solid #eee;margin:16px 0;}
.stButton>button.live-start {background:#009944;color:white;}
.stButton>button.live-send {background:#165DFF;color:white;}
</style>
"""
st.markdown(streamer_css, unsafe_allow_html=True)

# ── Auth Gate ──
from auth import check_auth, render_user_sidebar
check_auth()

# 会话状态初始化
if "running_session_id" not in st.session_state:
    st.session_state.running_session_id = None
if "live_state" not in st.session_state:
    st.session_state.live_state = None
if "barrage_list" not in st.session_state:
    st.session_state.barrage_list = []
if "pending_barrage" not in st.session_state:
    st.session_state.pending_barrage = None
if "pending_streamer" not in st.session_state:
    st.session_state.pending_streamer = False
if "auto_reply" not in st.session_state:
    st.session_state.auto_reply = True
if "auto_simulate" not in st.session_state:
    st.session_state.auto_simulate = False
if "simulate_interval" not in st.session_state:
    st.session_state.simulate_interval = 8
if "last_simulate_time" not in st.session_state:
    st.session_state.last_simulate_time = 0
if "reply_log" not in st.session_state:
    st.session_state.reply_log = []  # (弹幕, 回复, 来源)

# 侧边栏
with st.sidebar:
    st.header("🎙️ 主播直播控制台")

    # ── User info ──
    render_user_sidebar()
    st.divider()

    st.caption("产品经理后台：http://localhost:8501")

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
                st.success("✅ DeepSeek API Key 已生效，AI 功能已启用！")
            else:
                st.warning("请输入有效的 API Key")
        if not api_key:
            st.info("💡 使用 AI 功能需要 DeepSeek API Key，[点击获取](https://platform.deepseek.com/api_keys)")

    st.divider()

    sessions = get_all_live_sessions()
    if not sessions:
        st.warning("暂无直播场次，请前往产品经理后台创建")
    else:
        session_opt = st.selectbox("选择本场直播场次", [s["session_id"]+" | "+s["live_title"] for s in sessions])
        sel_sid = session_opt.split(" | ")[0]
        # 用户画像话术风格切换
        profile_style = st.radio("话术风格（适配不同观众）", ["亲民日常", "活泼年轻学生", "高端精致宝妈"])
        if st.button("加载本场直播配置", type="primary"):
            session_info = [s for s in sessions if s["session_id"] == sel_sid][0]
            plan_prod_ids = session_info["plan_product_list"]
            live_plan = {
                "session_id": sel_sid,
                "live_title": session_info["live_title"],
                "product_order": plan_prod_ids,
                "pm_notes": session_info["pm_notes"]
            }
            st.session_state.running_session_id = sel_sid
            st.session_state.live_state = {
                "session_id": sel_sid,
                "live_plan": live_plan,
                "barrages": [],
                "qa_records": [],
                "tool_records": [],
                "current_product_id": plan_prod_ids[0] if len(plan_prod_ids) > 0 else None,
                "user_profile": profile_style,
                "streamer_output": "",
                "field_control_output": "",
                "customer_output": "",
                "compliance_check_result": ""
            }
            st.session_state.barrage_list = []
            st.session_state.pending_barrage = None
            st.session_state.pending_streamer = False
            st.success("直播配置加载完成，可开始互动")
    st.divider()
    st.subheader("切换当前讲解商品")
    if st.session_state.running_session_id:
        plan_pids = st.session_state.live_state["live_plan"]["product_order"]
        prod_map = {}
        all_prods = get_all_products()
        for p in all_prods:
            prod_map[p["product_id"]] = p["product_name"]
        current_sel = st.selectbox("讲解商品", [prod_map[pid] for pid in plan_pids])
        target_pid = [k for k,v in prod_map.items() if v == current_sel][0]
        st.session_state.live_state["current_product_id"] = target_pid

    st.divider()
    st.subheader("🤖 自动应答设置")

    # 自动回复开关
    auto_reply = st.toggle("自动回复弹幕", value=st.session_state.auto_reply,
                           help="开启后 AI 自动应答每条弹幕")
    st.session_state.auto_reply = auto_reply

    # 自动模拟弹幕
    auto_simulate = st.toggle("自动模拟观众弹幕", value=st.session_state.auto_simulate,
                              help="开启后系统每隔几秒自动发出模拟弹幕")
    st.session_state.auto_simulate = auto_simulate

    if auto_simulate:
        interval = st.slider("模拟间隔（秒）", 3, 30, st.session_state.simulate_interval,
                             help="每隔多少秒自动发一条弹幕")
        st.session_state.simulate_interval = interval
        st.caption(f"⏱️ 每 {interval} 秒自动弹幕 | 已自动 {len(st.session_state.reply_log)} 条")

    st.divider()

# ── 主页面：处理待处理的 action ──
def process_barrage(barrage_text: str, emotion: BarrageEmotion = BarrageEmotion.NORMAL):
    """处理弹幕：简单问题秒回，复杂问题走 LLM Agent 工作流"""
    new_barrage = {"content": barrage_text, "emotion": emotion.value}
    st.session_state.barrage_list.append(new_barrage)
    st.session_state.live_state["barrages"] = st.session_state.barrage_list

    # 记录弹幕日志（规则引擎不调用 LLM 所以在这记录）
    try:
        add_barrage_log(st.session_state.running_session_id, barrage_text, emotion)
    except Exception:
        pass

    # ── 1. 先尝试规则引擎秒回 ──
    quick_reply = get_simple_reply(barrage_text)
    if quick_reply:
        # 简单问题直接秒回
        st.session_state.live_state["customer_output"] = quick_reply
        st.session_state.live_state["field_control_output"] = f"💨 规则秒回：「{barrage_text}」→ 已自动应答"
        st.session_state.live_state["compliance_check_result"] = "✅ 规则回复，内容安全"
        st.session_state.reply_log.append((barrage_text, quick_reply, "⚡规则秒回"))
        return

    # ── 2. 复杂问题走 LLM Agent ──
    try:
        graph_result = live_graph.invoke(st.session_state.live_state)
        st.session_state.live_state = graph_result
        reply_text = st.session_state.live_state.get("customer_output", "")
        st.session_state.reply_log.append((barrage_text, reply_text, "🧠AI 应答"))
    except Exception as e:
        err = f"⚠️ Agent 错误：{e}"
        st.session_state.live_state["customer_output"] = err
        st.session_state.live_state["field_control_output"] = err
        st.session_state.reply_log.append((barrage_text, err, "❌错误"))

def process_streamer_script():
    """生成主播讲解话术"""
    try:
        graph_result = live_graph.invoke(st.session_state.live_state)
        st.session_state.live_state = graph_result
    except Exception as e:
        st.session_state.live_state["streamer_output"] = f"⚠️ 话术生成失败：{e}"

# ── 自动模拟弹幕（按时间间隔触发）──
_AUTO_BARRAGE_POOL = [
    ("这个好吃吗？", BarrageEmotion.INTEREST),
    ("能不能再便宜点？", BarrageEmotion.DOUBT),
    ("生产日期是什么时候？", BarrageEmotion.NORMAL),
    ("买过的姐妹说说怎么样？", BarrageEmotion.HESITATE),
    ("草莓甜不甜？", BarrageEmotion.INTEREST),
    ("下单了，期待！", BarrageEmotion.INTEREST),
    ("冷链配送靠谱吗？不会化了吧？", BarrageEmotion.DOUBT),
    ("这个和超市比哪个好？", BarrageEmotion.NORMAL),
    ("多买有团购价吗？", BarrageEmotion.INTEREST),
    ("有没有无糖的？", BarrageEmotion.NORMAL),
    ("上次买的味道不错，回购！", BarrageEmotion.INTEREST),
    ("冰棍孩子爱吃吗？", BarrageEmotion.NORMAL),
    ("几天能到？", BarrageEmotion.NORMAL),
    ("这个和图片一样吗？", BarrageEmotion.DOUBT),
    ("过敏体质能吃吗？", BarrageEmotion.NORMAL),
]

if (st.session_state.auto_simulate and
    st.session_state.running_session_id and
    st.session_state.auto_reply):
    now = time.time()
    if now - st.session_state.last_simulate_time >= st.session_state.simulate_interval:
        st.session_state.last_simulate_time = now
        text, emotion = random.choice(_AUTO_BARRAGE_POOL)
        process_barrage(text, emotion)

# 处理手动 pending actions
if st.session_state.pending_barrage is not None:
    barrage_data = st.session_state.pending_barrage
    st.session_state.pending_barrage = None
    process_barrage(barrage_data["text"], barrage_data.get("emotion", BarrageEmotion.NORMAL))

if st.session_state.pending_streamer:
    st.session_state.pending_streamer = False
    process_streamer_script()

# ── 主页面渲染 ──
st.title("主播实时直播操作台")
if st.session_state.running_session_id is None:
    st.info("请在左侧侧边栏选择直播场次并加载配置后开播")
else:
    left_main, right_barrage = st.columns([2, 1])

    # 左侧：AI四Agent输出区
    with left_main:
        st.markdown('<div class="live-card">', unsafe_allow_html=True)
        st.subheader("1. 主播Agent 直播话术")
        streamer_output = st.session_state.live_state.get("streamer_output", "")
        st.markdown(f'<div class="streamer-output">{streamer_output}</div>', unsafe_allow_html=True)
        if st.button("生成本场讲解话术", type="secondary"):
            st.session_state.pending_streamer = True
            st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown('<div class="live-card">', unsafe_allow_html=True)
        st.subheader("2. 场控Agent 情绪与互动分析")
        field_output = st.session_state.live_state.get("field_control_output", "")
        st.markdown(f'<div class="field-output">{field_output}</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown('<div class="live-card">', unsafe_allow_html=True)
        st.subheader("3. 客服Agent 自动应答")
        customer_output = st.session_state.live_state.get("customer_output", "")
        st.markdown(f'<div class="customer-output">{customer_output}</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown('<div class="live-card">', unsafe_allow_html=True)
        st.subheader("4. 合规审查Agent 风险检测")
        compliance_text = st.session_state.live_state.get("compliance_check_result", "")
        if compliance_text and ("风险" in compliance_text or "违规" in compliance_text):
            st.markdown(f'<div class="compliance-risk customer-output">{compliance_text}</div>', unsafe_allow_html=True)
            st.error("⚠️ 检测到合规风险，请关注审查建议")
        elif compliance_text:
            st.markdown(f'<div class="compliance-safe customer-output">{compliance_text}</div>', unsafe_allow_html=True)
            st.success("✅ 内容合规")
        else:
            st.markdown('<div class="customer-output">暂无合规审查结果，发送弹幕或生成话术后自动触发</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    # 右侧：弹幕互动区
    with right_barrage:
        st.subheader("💬 弹幕互动区")

        # 使用 text_input + button 替代 form，避免 st.form + st.rerun() 的 DOM 冲突
        user_input = st.text_input(
            "模拟观众弹幕输入",
            placeholder="这个草莓新鲜吗？孕妇能吃吗？",
            key="barrage_input"
        )
        col_send, col_empty = st.columns([1, 2])
        with col_send:
            if st.button("📤 发送弹幕", type="primary", use_container_width=True):
                if user_input.strip():
                    st.session_state.pending_barrage = {
                        "text": user_input.strip(),
                        "emotion": BarrageEmotion.NORMAL
                    }
                    st.rerun()

        st.divider()

        # 快捷弹幕按钮
        st.caption("快捷模拟弹幕")
        quick_barrages = [
            "这个冰淇淋是进口的吗？", "现在下单多久能发货？", "价格有点贵啊",
            "有没有草莓味的？", "买两件有优惠吗？", "上次买的一个都化了",
            "保质期多久？", "孩子可以吃吗？", "在直播间买了，怎么查物流？",
            "比超市便宜多少？"
        ]
        # 情绪关键词映射
        emotion_keywords = {
            "价格": BarrageEmotion.DOUBT, "贵": BarrageEmotion.DOUBT,
            "化": BarrageEmotion.COMPLAIN,
            "优惠": BarrageEmotion.INTEREST, "便宜": BarrageEmotion.INTEREST,
        }
        cols = st.columns(2)
        for i, qbar in enumerate(quick_barrages):
            with cols[i % 2]:
                if st.button(qbar, key=f"qb_{i}", use_container_width=True):
                    # 自动识别情绪
                    emotion = BarrageEmotion.NORMAL
                    for kw, tag in emotion_keywords.items():
                        if kw in qbar:
                            emotion = tag
                            break
                    st.session_state.pending_barrage = {
                        "text": qbar,
                        "emotion": emotion
                    }
                    st.rerun()

        st.divider()

        # 弹幕 + 回复历史
        st.subheader("📝 弹幕 & 回复记录")
        if st.session_state.reply_log:
            for barrage, reply, source in reversed(st.session_state.reply_log[-30:]):
                emoji = {"⚡规则秒回": "⚡", "🧠AI 应答": "🧠", "❌错误": "❌"}.get(source, "💬")
                short_reply = reply[:60] + "..." if len(reply) > 60 else reply
                st.markdown(
                    f'<div class="barrage-item">'
                    f'<b>💬 {barrage}</b><br>'
                    f'<span style="color:#666;font-size:0.9em;">{emoji} {short_reply}</span>'
                    f'</div>',
                    unsafe_allow_html=True
                )
        elif st.session_state.barrage_list:
            for b in reversed(st.session_state.barrage_list):
                emoji_map = {"感兴趣": "🔥", "犹豫观望": "🤔", "质疑价格/品质": "❓",
                             "投诉售后/物流": "😤", "普通咨询": "💬"}
                emoji = emoji_map.get(b.get("emotion", ""), "💬")
                st.markdown(f'<div class="barrage-item">{emoji} {b["content"]}</div>', unsafe_allow_html=True)
        else:
            st.caption("暂无弹幕，输入弹幕或开启自动模拟开始互动")

        st.divider()

        # 重置按钮
        col_r1, col_r2 = st.columns(2)
        with col_r1:
            if st.button("🗑️ 清空记录", type="secondary", use_container_width=True):
                st.session_state.barrage_list = []
                st.session_state.reply_log = []
                st.session_state.live_state["barrages"] = []
                st.session_state.live_state["streamer_output"] = ""
                st.session_state.live_state["field_control_output"] = ""
                st.session_state.live_state["customer_output"] = ""
                st.session_state.live_state["compliance_check_result"] = ""
                st.session_state.pending_barrage = None
                st.rerun()
        with col_r2:
            if st.button("🔄 刷新页面", type="secondary", use_container_width=True):
                st.rerun()

# ── 安全自动轮询：仅在脚本末尾（DOM 完整后）触发 ──
if (st.session_state.auto_simulate
    and st.session_state.running_session_id
    and st.session_state.auto_reply
    and not st.session_state.get("_auto_rerun_guard", False)):
    st.session_state._auto_rerun_guard = True
    time.sleep(0.8)  # 短暂延迟让渲染完成
    st.session_state._auto_rerun_guard = False
    st.rerun()
