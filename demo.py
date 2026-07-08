"""
Live Commerce Agent — Interactive Chat Demo (Zero Dependencies)
Runs entirely on Python stdlib + SQLite. No pip install needed.
"""
import json
import os
import sys
import random
import sqlite3
from datetime import datetime

# Ensure we can import backend modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.database import init_database, get_connection
from backend.tools import (
    calculate_discount,
    check_inventory,
    recommend_products,
    search_product,
    get_shipping_info,
)
from backend.scripts.generator import ScriptGenerator


# ── Color helpers ──
class Color:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BOLD = '\033[1m'
    DIM = '\033[2m'
    END = '\033[0m'


def print_banner():
    print(f"""
{Color.CYAN}{Color.BOLD}╔══════════════════════════════════════════════════════╗
║     🎬  直 播 带 货 运 营 Agent  聊 天 框           ║
║     Live Commerce Multi-Agent Chat System            ║
╚══════════════════════════════════════════════════════╝{Color.END}
{Color.DIM}主播 | 场控 | 客服 | 合规审查 — 四Agent协作系统{Color.END}
{Color.DIM}输入 /help 查看命令  |  /quit 退出{Color.END}
""")


def print_help():
    print(f"""
{Color.BOLD}📋 可用命令:{Color.END}
{Color.GREEN}/chat <消息>{Color.END}     — 发送弹幕，Agent自动回复
{Color.GREEN}/script <类型>{Color.END}   — 生成话术（开场/产品介绍/促销提醒/互动提问/收尾）
{Color.GREEN}/products{Color.END}        — 查看所有商品
{Color.GREEN}/product <id>{Color.END}    — 查看商品详情
{Color.GREEN}/tools{Color.END}          — 查看可用工具列表
{Color.GREEN}/discount <id> [数量] [券]{Color.END} — 计算优惠
{Color.GREEN}/stock <id>{Color.END}     — 查询库存
{Color.GREEN}/recommend <标签>{Color.END} — 商品推荐（标签用逗号分隔）
{Color.GREEN}/search <关键词>{Color.END}  — 搜索商品
{Color.GREEN}/shipping <id> [地区]{Color.END} — 查询物流
{Color.GREEN}/report{Color.END}         — 生成本场复盘报告
{Color.GREEN}/session new{Color.END}    — 创建新直播场次
{Color.GREEN}/session end{Color.END}    — 结束当前场次
{Color.GREEN}/auto <数量>{Color.END}    — 自动模拟弹幕（默认10条）
{Color.GREEN}/clear{Color.END}          — 清屏
{Color.GREEN}/quit{Color.END}           — 退出
""")


class LiveChatSession:
    def __init__(self):
        self.session_id = None
        self.session_title = ""
        self.products = []
        self.chat_count = 0
        self.tool_call_count = 0
        self.script_gen = ScriptGenerator()
        self.start_time = None
        self._init_db()
        self._load_products()

    def _init_db(self):
        init_database()

    def _load_products(self):
        with get_connection() as conn:
            rows = conn.execute("SELECT * FROM products").fetchall()
        for row in rows:
            p = dict(row)
            p["selling_points"] = json.loads(p.get("selling_points", "[]"))
            p["discount_rule"] = json.loads(p.get("discount_rule", "{}"))
            p["target_audience"] = json.loads(p.get("target_audience", "[]"))
            self.products.append(p)

    def new_session(self, title=None):
        title = title or f"直播场次-{datetime.now().strftime('%m%d-%H%M')}"
        with get_connection() as conn:
            cursor = conn.execute(
                "INSERT INTO sessions (title, product_ids, status) VALUES (?, '[]', 'pending')",
                (title,),
            )
            self.session_id = cursor.lastrowid
            conn.execute(
                "UPDATE sessions SET status='live', start_time=? WHERE id=?",
                (datetime.now().isoformat(), self.session_id),
            )
        self.session_title = title
        self.start_time = datetime.now()
        self.chat_count = 0
        self.tool_call_count = 0
        print(f"\n{Color.GREEN}✅ 直播已开始！场次ID: {self.session_id}{Color.END}")
        print(f"   📺 {title}")
        print(f"   📦 可用商品: {len(self.products)} 个")
        print(f"   🕐 开始时间: {self.start_time.strftime('%H:%M:%S')}\n")

        # Auto-generate opening
        opening = self.script_gen.generate("开场", products=self.products[:5])
        print(f"{Color.CYAN}{Color.BOLD}🎤 主播晓涵 (开场话术):{Color.END}")
        print(f"{Color.CYAN}{opening}{Color.END}\n")

    def end_session(self):
        if not self.session_id:
            print(f"{Color.YELLOW}⚠️ 没有正在进行的直播场次{Color.END}")
            return
        with get_connection() as conn:
            conn.execute(
                "UPDATE sessions SET status='ended', end_time=? WHERE id=?",
                (datetime.now().isoformat(), self.session_id),
            )
        duration = (datetime.now() - self.start_time).seconds // 60
        print(f"\n{Color.GREEN}✅ 直播已结束！{Color.END}")
        print(f"   ⏱️ 时长: {duration} 分钟")
        print(f"   💬 弹幕: {self.chat_count} 条")
        print(f"   🔧 工具调用: {self.tool_call_count} 次")
        print(f"   📊 输入 /report 生成复盘报告\n")

        # Auto-generate closing
        closing = self.script_gen.generate("收尾", products=self.products[:5])
        print(f"{Color.CYAN}{Color.BOLD}🎤 主播晓涵 (收尾话术):{Color.END}")
        print(f"{Color.CYAN}{closing}{Color.END}\n")

    def handle_chat(self, message, user_name="观众"):
        """Process a chat message, similar to the orchestrator but without LLM."""
        if not self.session_id:
            print(f"{Color.YELLOW}⚠️ 请先创建直播场次: /session new{Color.END}")
            return

        msg_lower = message.lower()
        response = ""
        sentiment = "中性"
        is_objection = False
        tool_calls = []
        agent_trace = ["客服"]

        # ── Pattern matching for common questions ──
        if any(kw in msg_lower for kw in ["优惠", "便宜", "多少钱", "价格", "打折", "券", "怎么买划算"]):
            # Find relevant product
            pid = self._find_relevant_product(message)
            if pid:
                result = calculate_discount(product_id=pid)
                tool_calls.append({"name": "calculate_discount", "arguments": {"product_id": pid}})
                self.tool_call_count += 1

                details = result.get("discount_detail", [])
                detail_str = ""
                for d in details:
                    if d.get("amount", 0) > 0:
                        detail_str += f"【{d['description']}省¥{d['amount']}】"

                if result.get("saved", 0) > 0:
                    response = (
                        f"亲～{result['product_name']}直播间专属价¥{result['unit_price']}，"
                        f"叠加优惠后到手仅需{Color.RED}¥{result['final_price']}{Color.END}！"
                        f"省了¥{result['saved']}！{detail_str}"
                    )
                else:
                    response = (
                        f"{result['product_name']}当前售价¥{result['unit_price']}，"
                        f"可以叠加优惠券享受更多优惠哦～"
                    )
                sentiment = "感兴趣"

        elif any(kw in msg_lower for kw in ["库存", "还有吗", "卖完", "抢", "有货", "没货"]):
            pid = self._find_relevant_product(message)
            if pid:
                result = check_inventory(product_id=pid)
                tool_calls.append({"name": "check_inventory", "arguments": {"product_id": pid}})
                self.tool_call_count += 1
                status_icon = {"充足": "🟢", "紧张": "🟡", "售罄": "🔴"}
                icon = status_icon.get(result["status"], "")
                response = f"{icon} {result['product_name']}: {result['hint']}"
                sentiment = "中性" if result["status"] == "充足" else "犹豫"

        elif any(kw in msg_lower for kw in ["推荐", "适合", "哪个好", "选哪个", "送", "礼物"]):
            # Extract user tags from message
            tags = []
            if "妈妈" in message or "长辈" in message:
                tags = ["送礼", "长辈"]
            elif "孩子" in message or "宝宝" in message or "儿童" in message:
                tags = ["儿童", "安全"]
            elif "学生" in message:
                tags = ["学生", "性价比"]
            else:
                tags = ["品质", "热门"]

            result = recommend_products(user_tags=tags, session_id=self.session_id)
            tool_calls.append({"name": "recommend_products", "arguments": {"user_tags": tags}})
            self.tool_call_count += 1

            recs = result.get("recommendations", [])
            if recs:
                response = f"为您推荐 {len(recs)} 款商品：\n"
                for i, r in enumerate(recs[:3], 1):
                    response += f"  {i}. {Color.BOLD}{r['name']}{Color.END} — ¥{r['price']} | {r['match_reason']}\n"
            else:
                response = "亲，直播间正在介绍的商品性价比都很高，可以关注一下哦～"
            sentiment = "感兴趣"

        elif any(kw in msg_lower for kw in ["贵", "太贵", "便宜点", "砍价", "能不能"]):
            pid = self._find_relevant_product(message)
            product_name = ""
            if pid:
                for p in self.products:
                    if p["id"] == pid:
                        product_name = p["name"]
                        daily_cost = p["price"] / 90  # rough 3-month daily cost
                        response = (
                            f"亲～{product_name}的品质您放心！虽然价格看起来不低，但算下来"
                            f"每天只要{Color.RED}¥{daily_cost:.1f}{Color.END}，性价比超高！\n"
                            f"而且今天我们直播间还有专属优惠，叠加券更划算哦～"
                            f"库存也不多了，喜欢的话建议抓紧下手！💪"
                        )
                        break
            if not response:
                response = (
                    "亲，直播间的价格已经是渠道专属优惠了哦～而且品质有保障，"
                    "支持7天无理由退换，您可以放心购买！"
                )
            sentiment = "犹豫"
            is_objection = True

        elif any(kw in msg_lower for kw in ["退", "换", "售后", "保修", "坏了", "问题"]):
            response = (
                "亲，本店支持以下售后服务：\n"
                "  • 7天无理由退换（未拆封使用）\n"
                "  • 质量问题30天包换\n"
                "  • 一年质保（数码类）\n"
                "  • 退货运费险已为您投保\n"
                "如有问题可以联系店铺在线客服或拨打400客服热线～"
            )
            sentiment = "质疑"

        elif any(kw in msg_lower for kw in ["假", "骗", "真的吗", "靠谱", "信得过"]):
            response = (
                "亲～我们是有正规营业执照的官方旗舰店，所有商品:\n"
                "  ✅ 品牌官方授权，正品保障\n"
                "  ✅ 支持专柜验货\n"
                "  ✅ 假一赔三\n"
                "  ✅ 7天无理由退换\n"
                "您可以看看商品评价区，好评率都在98%以上哦！放心下单～"
            )
            sentiment = "质疑"
            is_objection = True

        elif any(kw in msg_lower for kw in ["发", "物流", "快递", "几天", "到", "运费"]):
            pid = self._find_relevant_product(message)
            if pid:
                # Try to extract region
                regions = ["北京", "上海", "广州", "深圳", "成都", "武汉", "杭州", "新疆", "西藏"]
                region = "默认"
                for r in regions:
                    if r in message:
                        region = r
                        break
                result = get_shipping_info(product_id=pid, region=region)
                tool_calls.append({"name": "get_shipping_info", "arguments": {"product_id": pid, "region": region}})
                self.tool_call_count += 1

                if result["is_free"]:
                    response = f"📦 {result['product_name']} 发往{region}：{Color.GREEN}包邮！{Color.END}预计{result['estimated_days']}送达～"
                else:
                    response = f"📦 {result['product_name']} 发往{region}：运费¥{result['shipping_cost']}，预计{result['estimated_days']}。{result.get('tip', '')}"
                sentiment = "中性"

        elif any(kw in msg_lower for kw in ["规格", "颜色", "尺码", "大小", "多大", "尺寸"]):
            response = (
                "亲～具体的规格参数可以看商品详情页哦！\n"
                "如果有尺码不确定的，建议参考详情页的尺码表，或者告诉客服您的身高体重帮您推荐～"
            )
            sentiment = "中性"

        elif any(kw in msg_lower for kw in ["成分", "配料", "材质", "含", "添加"]):
            pid = self._find_relevant_product(message)
            if pid:
                for p in self.products:
                    if p["id"] == pid:
                        response = (
                            f"{p['name']}的详细成分/材质请看商品详情页。\n"
                            f"⚠️ 注意事项：{p.get('precautions', '无特殊注意事项')}\n"
                            f"卖点：{', '.join(p.get('selling_points', [])[:3])}"
                        )
                        break
            sentiment = "中性"

        else:
            # Generic response
            response = (
                f"感谢您的提问！关于「{message[:30]}...」这个问题，建议您：\n"
                f"  • 查看商品详情页了解具体参数\n"
                f"  • 关注主播正在介绍的产品亮点\n"
                f"  • 如需专属推荐，输入 /recommend <您的需求>\n"
                f"有什么其他问题随时弹幕问我哦～"
            )
            sentiment = "中性"

        # Log to database
        self.chat_count += 1
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO chat_logs
                   (session_id, user_name, message, sentiment, intent,
                    agent_type, response, tool_calls, is_objection)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    self.session_id,
                    user_name,
                    message,
                    sentiment,
                    "价格异议" if is_objection and "贵" in msg_lower else "",
                    " | ".join(agent_trace),
                    response,
                    json.dumps(tool_calls, ensure_ascii=False),
                    1 if is_objection else 0,
                ),
            )

        # Print response nicely
        sent_emoji = {"感兴趣": "🟢", "犹豫": "🟡", "质疑": "🟠", "投诉": "🔴", "中性": "⚪"}
        print(f"\n{Color.BLUE}💬 [{user_name}]:{Color.END} {message}")
        if tool_calls:
            tools_str = ", ".join(tc["name"] for tc in tool_calls)
            print(f"{Color.DIM}   🔧 调用工具: {tools_str}{Color.END}")
        print(f"{Color.GREEN}🤖 客服小助手 {sent_emoji.get(sentiment, '')}:{Color.END}")
        print(f"{Color.GREEN}{response}{Color.END}")
        if is_objection:
            print(f"{Color.YELLOW}   ⚠️ 检测到异议信号，已启动应对策略{Color.END}")
        print()

    def _find_relevant_product(self, message):
        """Find the most relevant product ID from message."""
        for p in self.products:
            if p["name"] in message:
                return p["id"]
        # Return first product as default
        return self.products[0]["id"] if self.products else None

    def generate_script(self, script_type, product_id=None):
        """Generate a script segment."""
        product = None
        if product_id:
            for p in self.products:
                if p["id"] == product_id:
                    product = p
                    break

        content = self.script_gen.generate(
            script_type,
            product=product,
            products=self.products[:5],
        )

        print(f"\n{Color.CYAN}{Color.BOLD}🎤 主播晓涵 ({script_type}话术):{Color.END}")
        print(f"{Color.CYAN}{content}{Color.END}\n")
        return content

    def auto_simulate(self, count=10):
        """Auto-simulate bullet chats from the seed data."""
        data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
        chats_file = os.path.join(data_dir, "bullet_chats.json")

        if not os.path.exists(chats_file):
            print(f"{Color.RED}❌ 找不到模拟弹幕数据文件{Color.END}")
            return

        with open(chats_file, "r", encoding="utf-8") as f:
            bullet_chats = json.load(f)

        samples = random.sample(bullet_chats, min(count, len(bullet_chats)))

        print(f"\n{Color.YELLOW}🤖 开始自动模拟 {len(samples)} 条弹幕...{Color.END}\n")

        for i, chat in enumerate(samples, 1):
            print(f"{Color.DIM}--- [{i}/{len(samples)}] ---{Color.END}")
            self.handle_chat(chat["message"], chat["user"])

        print(f"{Color.GREEN}✅ 自动模拟完成！共处理 {len(samples)} 条弹幕{Color.END}")

    def show_products(self):
        print(f"\n{Color.BOLD}📦 商品列表 ({len(self.products)} 个){Color.END}\n")
        print(f"{'ID':<4} {'名称':<18} {'品类':<6} {'售价':<8} {'原价':<8} {'库存':<6} 状态")
        print("-" * 80)
        for p in self.products:
            status = "🟢充足" if p["stock"] > 300 else ("🟡紧张" if p["stock"] > 0 else "🔴售罄")
            print(f"{p['id']:<4} {p['name']:<18} {p['category']:<6} ¥{p['price']:<7} ¥{p['original_price']:<7} {p['stock']:<6} {status}")
        print()

    def show_product_detail(self, pid):
        for p in self.products:
            if p["id"] == pid:
                print(f"\n{Color.BOLD}📦 {p['name']}{Color.END}")
                print(f"  品类: {p['category']}")
                print(f"  售价: {Color.RED}¥{p['price']}{Color.END} (原价 ¥{p['original_price']})")
                print(f"  库存: {p['stock']} 件")
                print(f"  卖点: {', '.join(p.get('selling_points', []))}")
                print(f"  目标人群: {', '.join(p.get('target_audience', []))}")
                print(f"  优惠规则: {json.dumps(p.get('discount_rule', {}), ensure_ascii=False)}")
                print(f"  ⚠️ 注意事项: {p.get('precautions', '无')}")
                print()
                return
        print(f"{Color.RED}❌ 商品ID {pid} 不存在{Color.END}")

    def show_tools(self):
        print(f"""
{Color.BOLD}🛠️ 可用工具列表{Color.END}

1. {Color.GREEN}calculate_discount{Color.END}  — 优惠计算（支持满减+折扣+优惠券叠加）
   参数: product_id, quantity?, coupon_code?

2. {Color.GREEN}check_inventory{Color.END}   — 库存查询（返回库存数量和状态）
   参数: product_id

3. {Color.GREEN}recommend_products{Color.END} — 商品推荐（基于用户标签和预算）
   参数: user_tags[], budget?, category?

4. {Color.GREEN}search_product{Color.END}     — 商品搜索（按关键词）
   参数: keyword, category?

5. {Color.GREEN}get_shipping_info{Color.END} — 物流查询（运费和时效）
   参数: product_id, region?
""")

    def show_report(self):
        """Generate and show a mini review report."""
        if not self.session_id:
            print(f"{Color.YELLOW}⚠️ 请先创建直播场次{Color.END}")
            return

        from backend.reports.reviewer import ReviewReporter
        reporter = ReviewReporter()

        print(f"\n{Color.YELLOW}📊 正在生成复盘报告...{Color.END}")
        report = reporter.generate(self.session_id)

        if "error" in report:
            print(f"{Color.RED}❌ {report['error']}{Color.END}")
            return

        print(f"""
{Color.BOLD}{Color.CYAN}╔══════════════════════════════════════════════════════╗
║               📊 直 播 复 盘 报 告                     ║
╚══════════════════════════════════════════════════════╝{Color.END}

{Color.BOLD}📋 基本数据{Color.END}
  弹幕总数: {report['total_chats']}
  工具调用: {report.get('tool_call_stats', {}).get('total_calls', 0)}

{Color.BOLD}😊 情绪分布{Color.END}""")
        sentiments = report.get("sentiment_distribution", {})
        total = sum(sentiments.values()) or 1
        for k, v in sentiments.items():
            bar = "█" * int(v / max(total, 1) * 20)
            print(f"  {k}: {bar} {v} ({v/total*100:.1f}%)")

        print(f"\n{Color.BOLD}🔝 高频问题{Color.END}")
        questions = report.get("high_freq_questions", [])[:5]
        if questions:
            for i, q in enumerate(questions, 1):
                print(f"  {i}. {q['category']} — {q['count']}次")
        else:
            print("  (暂无足够数据)")

        print(f"\n{Color.BOLD}🚧 转化阻碍{Color.END}")
        blockers = report.get("conversion_blockers", [])
        if blockers:
            for b in blockers:
                print(f"  [{b['severity']}] {b['type']}: {b.get('suggestion', '')}")
        else:
            print("  ✅ 未发现明显转化阻碍")

        print(f"\n{Color.BOLD}💡 优化建议{Color.END}")
        for s in report.get("suggestions", [])[:3]:
            print(f"  [{s['priority']}] {s['area']}")

        print(f"\n{Color.BOLD}📋 下期排品建议{Color.END}")
        next_plan = report.get("next_plan", [])[:5]
        for item in next_plan:
            print(f"  {item['recommended_position']}: {item['name']} (评分: {item.get('score', 0)})")

        full = report.get("full_report", "")
        if full:
            report_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
            report_file = os.path.join(report_dir, f"report_{self.session_id}.md")
            with open(report_file, "w", encoding="utf-8") as f:
                f.write(full)
            print(f"\n{Color.GREEN}📥 完整报告已保存至: {report_file}{Color.END}")

        print()


def main():
    session = LiveChatSession()
    print_banner()

    # Auto-start a session
    session.new_session("晓涵的精选好物专场")

    while True:
        try:
            cmd = input(f"{Color.BOLD}💬 > {Color.END}").strip()
            if not cmd:
                continue

            parts = cmd.split(maxsplit=1)
            command = parts[0].lower()
            arg = parts[1] if len(parts) > 1 else ""

            if command == "/quit" or command == "/exit":
                if session.session_id:
                    session.end_session()
                print(f"{Color.CYAN}👋 再见！感谢使用直播带货运营Agent～{Color.END}")
                break

            elif command == "/help":
                print_help()

            elif command == "/clear":
                os.system("cls" if os.name == "nt" else "clear")
                print_banner()

            elif command == "/chat":
                if not arg:
                    print(f"{Color.YELLOW}用法: /chat <弹幕消息>{Color.END}")
                else:
                    session.handle_chat(arg)

            elif command == "/script":
                if not arg:
                    print(f"{Color.YELLOW}用法: /script <开场|产品介绍|促销提醒|互动提问|收尾> [商品ID]{Color.END}")
                else:
                    script_args = arg.split()
                    script_type = script_args[0]
                    pid = int(script_args[1]) if len(script_args) > 1 and script_args[1].isdigit() else None
                    valid_types = ["开场", "产品介绍", "促销提醒", "互动提问", "收尾"]
                    if script_type in valid_types:
                        session.generate_script(script_type, pid)
                    else:
                        print(f"{Color.YELLOW}支持的话术类型: {', '.join(valid_types)}{Color.END}")

            elif command == "/products":
                session.show_products()

            elif command == "/product":
                if not arg or not arg.isdigit():
                    print(f"{Color.YELLOW}用法: /product <商品ID>{Color.END}")
                else:
                    session.show_product_detail(int(arg))

            elif command == "/tools":
                session.show_tools()

            elif command == "/discount":
                if not arg:
                    print(f"{Color.YELLOW}用法: /discount <商品ID> [数量] [优惠券]{Color.END}")
                else:
                    d_args = arg.split()
                    pid = int(d_args[0])
                    qty = int(d_args[1]) if len(d_args) > 1 and d_args[1].isdigit() else 1
                    coupon = d_args[2] if len(d_args) > 2 else None
                    result = calculate_discount(product_id=pid, quantity=qty, coupon_code=coupon)
                    print(f"\n{Color.BOLD}💰 优惠计算结果:{Color.END}")
                    print(f"  商品: {result['product_name']}")
                    print(f"  数量: {result['quantity']} x ¥{result['unit_price']} = ¥{result['original_total']}")
                    for d in result.get("discount_detail", []):
                        if d.get("amount", 0) > 0:
                            print(f"  {d['description']}: -¥{d['amount']}")
                    print(f"  {Color.RED}到手价: ¥{result['final_price']}{Color.END} (省 ¥{result['saved']})")
                    print()

            elif command == "/stock":
                if not arg or not arg.isdigit():
                    print(f"{Color.YELLOW}用法: /stock <商品ID>{Color.END}")
                else:
                    result = check_inventory(product_id=int(arg))
                    icons = {"充足": "🟢", "紧张": "🟡", "售罄": "🔴"}
                    print(f"\n{icons.get(result['status'], '')} {result['product_name']}: {result['status']} — {result['hint']}\n")

            elif command == "/recommend":
                tags = [t.strip() for t in arg.split(",")] if arg else ["热门"]
                result = recommend_products(user_tags=tags)
                print(f"\n{Color.BOLD}🎯 基于「{', '.join(tags)}」的推荐:{Color.END}")
                for i, r in enumerate(result.get("recommendations", [])[:5], 1):
                    print(f"  {i}. {Color.BOLD}{r['name']}{Color.END} — ¥{r['price']} | {r['match_reason']}")
                print()

            elif command == "/search":
                if not arg:
                    print(f"{Color.YELLOW}用法: /search <关键词>{Color.END}")
                else:
                    result = search_product(keyword=arg)
                    items = result.get("results", [])
                    print(f"\n{Color.BOLD}🔍 搜索「{arg}」结果 ({len(items)} 个):{Color.END}")
                    for item in items:
                        print(f"  {Color.BOLD}{item['name']}{Color.END} [{item['category']}] ¥{item['price']} | 库存: {item['stock']}")
                    print()

            elif command == "/shipping":
                if not arg:
                    print(f"{Color.YELLOW}用法: /shipping <商品ID> [地区]{Color.END}")
                else:
                    s_args = arg.split()
                    pid = int(s_args[0])
                    region = s_args[1] if len(s_args) > 1 else "默认"
                    result = get_shipping_info(product_id=pid, region=region)
                    print(f"\n{Color.BOLD}📦 {result['product_name']} 物流信息:{Color.END}")
                    print(f"  地区: {result.get('region', region)}")
                    shipping_display = "包邮" if result["is_free"] else f"¥{result['shipping_cost']}"
                    print(f"  运费: {shipping_display}")
                    print(f"  预计: {result['estimated_days']}")
                    print(f"  {result.get('tip', '')}")
                    print()

            elif command == "/report":
                session.show_report()

            elif command == "/session":
                if arg == "new":
                    session.new_session()
                elif arg == "end":
                    session.end_session()
                else:
                    print(f"{Color.YELLOW}用法: /session <new|end>{Color.END}")

            elif command == "/auto":
                count = int(arg) if arg and arg.isdigit() else 10
                session.auto_simulate(count)

            else:
                # Treat as direct chat message
                session.handle_chat(cmd)

        except KeyboardInterrupt:
            print(f"\n{Color.CYAN}👋 再见！{Color.END}")
            break
        except Exception as e:
            print(f"{Color.RED}❌ 错误: {e}{Color.END}")


if __name__ == "__main__":
    main()
