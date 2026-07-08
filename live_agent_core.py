import sqlite3
import json
import logging
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from threading import Lock
from typing import List, Dict, Any, Optional, TypedDict
from langgraph.graph import StateGraph, START, END
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage

from order_store import get_all_products, get_product, calc_shipping

logger = logging.getLogger(__name__)
DB_ROOT = Path(__file__).parent / "data"
LIVE_LOG_DB = DB_ROOT / "live_log.db"
_write_lock = Lock()

# 弹幕情绪分类
class BarrageEmotion(StrEnum):
    INTEREST = "感兴趣"
    HESITATE = "犹豫观望"
    DOUBT = "质疑价格/品质"
    COMPLAIN = "投诉售后/物流"
    NORMAL = "普通咨询"

# 直播日志数据库表结构
LIVE_LOG_SCHEMA = """
CREATE TABLE IF NOT EXISTS live_session (
    session_id TEXT PRIMARY KEY,
    live_title TEXT NOT NULL,
    start_time TEXT DEFAULT (datetime('now','localtime')),
    end_time TEXT,
    plan_product_list TEXT, -- JSON 本场排品
    pm_notes TEXT -- 产品经理备注
);

CREATE TABLE IF NOT EXISTS live_barrage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    content TEXT NOT NULL,
    emotion_tag TEXT NOT NULL,
    create_time TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY(session_id) REFERENCES live_session(session_id)
);

CREATE TABLE IF NOT EXISTS live_tool_call_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    input_params TEXT,
    output_result TEXT,
    call_time TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY(session_id) REFERENCES live_session(session_id)
);

CREATE TABLE IF NOT EXISTS live_qa_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    barrage_content TEXT NOT NULL,
    ai_answer TEXT NOT NULL,
    agent_type TEXT NOT NULL, -- 主播/场控/客服/合规
    create_time TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY(session_id) REFERENCES live_session(session_id)
);

CREATE TABLE IF NOT EXISTS live_review_report (
    report_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    hot_question TEXT, -- JSON 高频问题
    block_point TEXT, -- JSON 转化阻碍
    optimize_suggest TEXT,
    create_time TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY(session_id) REFERENCES live_session(session_id)
);
"""

# 日志数据库上下文
class LiveLogDB:
    def __enter__(self):
        _write_lock.acquire()
        DB_ROOT.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(LIVE_LOG_DB), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(LIVE_LOG_SCHEMA)
        return self.conn
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.conn.rollback()
        else:
            self.conn.commit()
        self.conn.close()
        _write_lock.release()

# 工具函数（Function Calling）
@tool
def query_product_stock(product_id: str) -> str:
    """查询商品实时库存
    Args:
        product_id: 商品唯一ID
    """
    prod = get_product(product_id)
    if not prod:
        return "查询失败：该商品不存在"
    res = f"【{prod['product_name']}】当前库存：{prod['stock']}件，直播标签：{prod['live_tag']}"
    return res

@tool
def calculate_promotion_total(product_id_list: str, buy_num_map: str) -> str:
    """计算多件商品直播优惠后总价、运费
    Args:
        product_id_list: 逗号分隔商品ID字符串
        buy_num_map: JSON字符串，key=商品ID value=购买数量
    """
    ids = product_id_list.split(",")
    num_dict = json.loads(buy_num_map)
    subtotal = 0
    detail = []
    for pid in ids:
        pid = pid.strip()
        prod = get_product(pid)
        if not prod:
            continue
        qty = num_dict.get(pid, 1)
        item_sub = prod["price"] * qty
        subtotal += item_sub
        detail.append(f"{prod['product_name']} ×{qty} 原价${item_sub:.2f}")
    ship = calc_shipping(subtotal)
    total = subtotal + ship
    text = "价格明细：\n" + "\n".join(detail)
    text += f"\n商品原价合计：${subtotal:.2f}\n运费：${ship:.2f}\n应付总价：${total:.2f}"
    return text

@tool
def get_product_sell_info(product_id: str) -> str:
    """获取商品完整直播资料：卖点、优惠、售后注意事项"""
    prod = get_product(product_id)
    if not prod:
        return "商品不存在"
    data = f"""
商品名称：{prod['product_name']}
直播标签：{prod['live_tag']}
原价：${prod['price']} 直播间Prime价：${prod['prime_price']}
核心卖点：{"、".join(prod['selling_points'])}
直播优惠规则：{"、".join(prod['promotion_rule'])}
售后&注意事项：{prod['notice']}
当前库存：{prod['stock']}件
"""
    return data

# ── 规则引擎：简单弹幕秒回（无需 LLM，节省 API 调用） ──

_SIMPLE_REPLIES = {
    "你好": "欢迎来到直播间！🎉 今天给大家带来 Whole Foods 冷冻生鲜专场～有什么想了解的随时问哦！",
    "主播好": "你好呀～欢迎欢迎！💕 今天全场好物，先点个关注不迷路！",
    "多少钱": "亲～不同商品价格不同哦，可以告诉我想了解哪个，我帮你查！💰 全场满 $99 包邮～",
    "包邮吗": "满 $99 免运费哦！📦 不满的话统一 $8 运费，多买几件更划算～",
    "怎么买": "左边购物车点进去直接下单就行～🛒 支持信用卡/PayPal，有问题随时问我！",
    "发货时间": "下单后 24 小时内发货 ⏱️，通常 3-5 个工作日到货，生鲜都是冷链配送哦～",
    "保质期": "冷冻食品零下 18℃ 保存，保质期 12 个月 📅，收到后尽快放冰箱！",
    "孕妇": "我们大部分商品配料天然，孕妇和儿童都可以食用 🤰，具体可以看商品详情页～",
    "过敏": "含乳制品/坚果的商品在详情页都有标注 ⚠️，过敏体质下单前留意下哦！",
    "优惠": "今天是直播专场价，比平时便宜不少！🎁 多件还有折上折，具体看优惠规则～",
    "下单了": "感谢支持！🙏 已收到你的订单，仓库马上安排打包发货～有问题随时联系客服！",
}

def get_simple_reply(barrage_text: str) -> str | None:
    """规则匹配简单弹幕，命中返回秒回话术，未命中返回 None（需 LLM 处理）"""
    text = barrage_text.strip().lower()
    for keyword, reply in _SIMPLE_REPLIES.items():
        if keyword in text:
            return reply
    return None

# 全局LLM与工具注册（延迟初始化，默认 DeepSeek，支持运行时切换）
_llm = None
_llm_with_tools = None
_llm_api_key = "sk-675cf81fd6eb4007b89bb921969c781e"
_llm_base_url = "https://api.deepseek.com"
_llm_model = "deepseek-chat"

def set_llm_config(api_key: str = None, base_url: str = None, model: str = None):
    """运行时设置 LLM 配置，重置已有实例"""
    global _llm, _llm_with_tools, _llm_api_key, _llm_base_url, _llm_model
    if api_key:
        _llm_api_key = api_key
    if base_url:
        _llm_base_url = base_url
    if model:
        _llm_model = model
    _llm = None
    _llm_with_tools = None

def _get_llm():
    global _llm
    if _llm is None:
        kwargs = {
            "model": _llm_model,
            "temperature": 0.7,
            "base_url": _llm_base_url,
        }
        if _llm_api_key:
            kwargs["api_key"] = _llm_api_key
        _llm = ChatOpenAI(**kwargs)
    return _llm

def _get_llm_with_tools():
    global _llm_with_tools
    if _llm_with_tools is None:
        tools = [query_product_stock, calculate_promotion_total, get_product_sell_info]
        _llm_with_tools = _get_llm().bind_tools(tools)
    return _llm_with_tools

# Agent状态定义
class LiveStreamState(TypedDict):
    session_id: str
    live_plan: Dict[str, Any] # 本场直播排品、流程
    barrages: List[Dict[str, Any]] # 弹幕列表
    qa_records: List[Dict[str, Any]]
    tool_records: List[Dict[str, Any]]
    current_product_id: Optional[str]
    user_profile: str # 用户画像风格
    streamer_output: str # 主播输出话术
    field_control_output: str # 场控输出
    customer_output: str # 客服应答
    compliance_check_result: str # 合规审查结果

# 1. 主播Agent节点：生成直播全流程话术
def agent_streamer(state: LiveStreamState) -> LiveStreamState:
    try:
        plan = state["live_plan"]
        current_pid = state.get("current_product_id")
        profile = state["user_profile"]
        if current_pid:
            prod_info = get_product_sell_info(current_pid)
            prompt = f"""
你是专业直播带货主播，面向{profile}风格用户，根据商品资料生成产品介绍话术，口语化、有感染力，禁止虚假宣传。
商品资料：{prod_info}
要求：包含引入、卖点讲解、优惠提醒、互动提问、引导下单。
"""
        else:
            product_list = [get_product(p) for p in plan["product_order"]]
            prod_text = "\n".join([f"{p['product_name']} | {p['live_tag']}" for p in product_list])
            prompt = f"""
生成整场直播完整流程话术：开场暖场、产品轮播介绍节奏、多轮促销提醒、互动引导、收尾下播。
本场排品顺序：{prod_text}
用户画像风格：{profile}
禁止夸大功效、虚假价格。
"""
        resp = _get_llm().invoke(prompt)
        state["streamer_output"] = resp.content
    except Exception as e:
        err_msg = str(e)
        if "api_key" in err_msg.lower() or "apikey" in err_msg.lower():
            state["streamer_output"] = "⚠️ 未配置 DeepSeek API Key，请在侧边栏输入 API Key 后重试。获取地址：https://platform.deepseek.com/api_keys"
        else:
            state["streamer_output"] = f"⚠️ AI 话术生成失败：{err_msg}"
    return state

# 2. 场控Agent节点：弹幕情绪分类、高频问题统计、流量互动
def agent_field_control(state: LiveStreamState) -> LiveStreamState:
    try:
        barrages = state["barrages"]
        if not barrages:
            state["field_control_output"] = "暂无弹幕，等待观众互动"
            return state
        barrage_text = "\n".join([f"{b['content']}" for b in barrages])
        prompt = f"""
你是直播场控，对下面所有弹幕做情绪分类（感兴趣/犹豫观望/质疑/投诉/普通咨询），统计高频问题，输出引导互动话术。
弹幕列表：{barrage_text}
输出格式：
1. 情绪分类统计
2. Top3高频观众问题
3. 主播互动引导话术
"""
        resp = _get_llm().invoke(prompt)
        state["field_control_output"] = resp.content
    except Exception as e:
        err_msg = str(e)
        if "api_key" in err_msg.lower() or "apikey" in err_msg.lower():
            state["field_control_output"] = "⚠️ 未配置 DeepSeek API Key，场控情绪分析不可用"
        else:
            state["field_control_output"] = f"⚠️ 场控分析失败：{err_msg}"
    return state

# 3. 客服Agent节点：弹幕问答、调用工具处理价格/库存/优惠
def agent_customer(state: LiveStreamState) -> LiveStreamState:
    try:
        barrages = state["barrages"]
        if not barrages:
            state["customer_output"] = ""
            return state
        qa_prompt = f"""
你是直播间客服，针对观众弹幕问题回答，需要时调用库存/优惠计算工具，处理价格、规格、售后、优惠、库存、适用人群、异议质疑。
弹幕：{[b['content'] for b in barrages]}
规则：不夸大、清晰计算优惠、库存不足如实告知、售后问题统一规范回复。
"""
        resp = _get_llm_with_tools().invoke(qa_prompt)
        state["customer_output"] = resp.content
        # 记录工具调用日志
        for tool_call in resp.tool_calls:
            with LiveLogDB() as conn:
                conn.execute("""
                INSERT INTO live_tool_call_log(session_id, tool_name, input_params, output_result)
                VALUES (?, ?, ?, ?)
                """, (state["session_id"], tool_call["name"], json.dumps(tool_call["args"]), ""))
        # 记录问答日志
        for b in barrages:
            with LiveLogDB() as conn:
                conn.execute("""
                INSERT INTO live_qa_log(session_id, barrage_content, ai_answer, agent_type)
                VALUES (?, ?, ?, ?)
                """, (state["session_id"], b["content"], resp.content, "客服Agent"))
    except Exception as e:
        err_msg = str(e)
        if "api_key" in err_msg.lower() or "apikey" in err_msg.lower():
            state["customer_output"] = "⚠️ 未配置 DeepSeek API Key，客服自动应答不可用"
        else:
            state["customer_output"] = f"⚠️ 客服应答失败：{err_msg}"
    return state

# 4. 合规审查Agent节点：风控违规话术
def agent_compliance(state: LiveStreamState) -> LiveStreamState:
    try:
        all_text = f"""
主播话术：{state['streamer_output']}
客服回答：{state['customer_output']}
弹幕内容：{[b['content'] for b in state['barrages']]}
"""
        prompt = """
合规审查专员，检查内容是否存在：虚假宣传、夸大疗效、虚假低价、绝对化用语（最、第一、顶级）、误导消费者、违规承诺售后。
有违规则列出风险点+修改建议；无违规输出【内容合规，可正常直播】。
"""
        resp = _get_llm().invoke(prompt + all_text)
        state["compliance_check_result"] = resp.content
    except Exception as e:
        err_msg = str(e)
        if "api_key" in err_msg.lower() or "apikey" in err_msg.lower():
            state["compliance_check_result"] = "⚠️ 未配置 DeepSeek API Key，合规审查不可用"
        else:
            state["compliance_check_result"] = f"⚠️ 合规审查失败：{err_msg}"
    return state

# 构建LangGraph工作流
def build_live_graph():
    graph = StateGraph(LiveStreamState)
    graph.add_node("主播Agent", agent_streamer)
    graph.add_node("场控Agent", agent_field_control)
    graph.add_node("客服Agent", agent_customer)
    graph.add_node("合规审查Agent", agent_compliance)
    graph.add_edge(START, "主播Agent")
    graph.add_edge("主播Agent", "场控Agent")
    graph.add_edge("场控Agent", "客服Agent")
    graph.add_edge("客服Agent", "合规审查Agent")
    graph.add_edge("合规审查Agent", END)
    return graph.compile()

live_graph = build_live_graph()

# 直播日志CRUD工具
def create_live_session(session_id: str, live_title: str, product_order: List[str], pm_notes: str = ""):
    with LiveLogDB() as conn:
        conn.execute("""
        INSERT INTO live_session(session_id, live_title, plan_product_list, pm_notes)
        VALUES (?, ?, ?, ?)
        """, (session_id, live_title, json.dumps(product_order), pm_notes))

def add_barrage_log(session_id: str, content: str, emotion: BarrageEmotion):
    with LiveLogDB() as conn:
        conn.execute("""
        INSERT INTO live_barrage(session_id, content, emotion_tag)
        VALUES (?, ?, ?)
        """, (session_id, content, emotion.value))

def generate_review_report(session_id: str) -> Dict[str, Any]:
    """自动生成直播复盘报告：高频问题、转化阻碍、优化建议"""
    with LiveLogDB() as conn:
        # 获取弹幕、问答
        barrages = [dict(r) for r in conn.execute("SELECT * FROM live_barrage WHERE session_id=?", (session_id,)).fetchall()]
        qa_logs = [dict(r) for r in conn.execute("SELECT * FROM live_qa_log WHERE session_id=?", (session_id,)).fetchall()]
        tool_logs = [dict(r) for r in conn.execute("SELECT * FROM live_tool_call_log WHERE session_id=?", (session_id,)).fetchall()]
        session_info = dict(conn.execute("SELECT * FROM live_session WHERE session_id=?", (session_id,)).fetchone())
    # LLM生成复盘
    barrage_text = "\n".join([b["content"] + " | 情绪:" + b["emotion_tag"] for b in barrages])
    qa_text = "\n".join([q["barrage_content"] + " | 回复:" + q["ai_answer"] for q in qa_logs])
    prompt = f"""
基于本场直播数据生成专业销售复盘报告，分三块：
1. 高频观众问题汇总（Top5）
2. 直播转化阻碍（价格顾虑/库存/售后/话术问题）
3. 下一场直播优化建议（排品、话术、福利、互动）
弹幕数据：{barrage_text}
问答记录：{qa_text}
"""
    try:
        report_content = _get_llm().invoke(prompt).content
    except Exception as e:
        err_msg = str(e)
        if "api_key" in err_msg.lower() or "apikey" in err_msg.lower():
            report_content = "⚠️ 未配置 DeepSeek API Key，无法生成 AI 复盘报告。请在侧边栏设置 API Key。"
        else:
            report_content = f"⚠️ 复盘报告生成失败：{err_msg}"
    hot_q = [b["content"] for b in barrages][:5]
    report_data = {
        "session_info": session_info,
        "hot_questions": hot_q,
        "report_text": report_content,
        "barrage_count": len(barrages),
        "tool_call_count": len(tool_logs)
    }
    # 入库报告
    report_id = f"R{datetime.now().strftime('%Y%m%d%H%M%S')}"
    with LiveLogDB() as conn:
        conn.execute("""
        INSERT INTO live_review_report(report_id, session_id, hot_question, block_point, optimize_suggest)
        VALUES (?, ?, ?, ?, ?)
        """, (report_id, session_id, json.dumps(hot_q), "", report_content))
    return report_data

def get_all_live_sessions() -> List[Dict[str, Any]]:
    with LiveLogDB() as conn:
        rows = conn.execute("SELECT * FROM live_session ORDER BY start_time DESC").fetchall()
        res = []
        for r in rows:
            d = dict(r)
            d["plan_product_list"] = json.loads(d["plan_product_list"])
            res.append(d)
        return res

def get_session_barrage(session_id: str) -> List[Dict[str, Any]]:
    with LiveLogDB() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM live_barrage WHERE session_id=?", (session_id,)).fetchall()]
