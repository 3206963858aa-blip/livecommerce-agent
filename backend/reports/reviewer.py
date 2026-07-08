"""
Review Report Generator — generates post-session analysis reports.
"""
from __future__ import annotations
import json
from collections import Counter
from datetime import datetime

from ..database import get_connection


class ReviewReporter:
    """Generates live-streaming review reports."""

    def generate(self, session_id: int) -> dict:
        """
        Generate a comprehensive review report for a session.

        Returns dict with:
            - high_freq_questions: Top 10 frequent questions
            - conversion_blockers: Identified conversion obstacles
            - suggestions: Optimization suggestions
            - sentiment_distribution: Sentiment breakdown
            - tool_call_stats: Tool usage statistics
            - full_report: Markdown formatted report
            - next_plan: Next session product plan
        """
        with get_connection() as conn:
            session = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()

            if not session:
                return {"error": f"Session {session_id} 不存在"}

            chats = conn.execute(
                "SELECT * FROM chat_logs WHERE session_id = ? ORDER BY timestamp",
                (session_id,),
            ).fetchall()

            tool_logs = conn.execute(
                "SELECT * FROM tool_call_logs WHERE session_id = ? ORDER BY timestamp",
                (session_id,),
            ).fetchall()

            product_ids = json.loads(session["product_ids"])
            if product_ids:
                placeholders = ",".join("?" * len(product_ids))
                products = conn.execute(
                    f"SELECT * FROM products WHERE id IN ({placeholders})",
                    product_ids,
                ).fetchall()
            else:
                products = conn.execute("SELECT * FROM products").fetchall()

        session_data = dict(session)
        chat_list = [dict(c) for c in chats]
        tool_list = [dict(t) for t in tool_logs]
        product_list = [dict(p) for p in products]

        # 1. Sentiment Distribution
        sentiments = [c.get("sentiment", "中性") for c in chat_list]
        sentiment_counts = dict(Counter(sentiments))
        sentiment_dist = {
            "感兴趣": sentiment_counts.get("感兴趣", 0),
            "犹豫": sentiment_counts.get("犹豫", 0),
            "质疑": sentiment_counts.get("质疑", 0),
            "投诉": sentiment_counts.get("投诉", 0),
            "中性": sentiment_counts.get("中性", 0),
        }

        # 2. High Frequency Questions Analysis
        question_groups = self._group_questions(chat_list)

        # 3. Conversion Blockers
        blockers = self._identify_blockers(chat_list, sentiment_counts)

        # 4. Suggestions
        suggestions = self._generate_suggestions(
            chat_list, blockers, sentiment_counts, product_list
        )

        # 5. Tool Call Stats
        tool_stats = self._analyze_tool_usage(tool_list)

        # 6. Next Plan
        next_plan = self._plan_next_session(product_list, chat_list, sentiment_counts)

        # 7. Full Report (Markdown)
        full_report = self._build_markdown_report(
            session_data, chat_list, tool_list, product_list,
            sentiment_dist, question_groups, blockers, suggestions, next_plan,
        )

        # Save to database
        with get_connection() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO review_reports
                   (session_id, high_freq_questions, conversion_blockers,
                    suggestions, sentiment_distribution, tool_call_stats,
                    full_report, next_plan)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session_id,
                    json.dumps(question_groups[:10], ensure_ascii=False),
                    json.dumps(blockers, ensure_ascii=False),
                    json.dumps(suggestions, ensure_ascii=False),
                    json.dumps(sentiment_dist, ensure_ascii=False),
                    json.dumps(tool_stats, ensure_ascii=False),
                    full_report,
                    json.dumps(next_plan, ensure_ascii=False),
                ),
            )

        return {
            "id": session_id,
            "session_id": session_id,
            "generated_at": datetime.now().isoformat(),
            "total_chats": len(chat_list),
            "high_freq_questions": question_groups[:10],
            "conversion_blockers": blockers,
            "suggestions": suggestions,
            "sentiment_distribution": sentiment_dist,
            "tool_call_stats": tool_stats,
            "full_report": full_report,
            "next_plan": next_plan,
        }

    def _group_questions(self, chat_list: list) -> list:
        """Group and rank frequent question types."""
        intents = [c.get("intent", "") for c in chat_list if c.get("intent")]
        intent_counts = Counter(intents)

        questions = []
        for intent, count in intent_counts.most_common(10):
            # Find example messages
            examples = [
                c["message"] for c in chat_list
                if c.get("intent") == intent
            ][:3]

            questions.append({
                "category": intent,
                "count": count,
                "percentage": round(count / len(chat_list) * 100, 1) if chat_list else 0,
                "examples": examples,
            })

        # Add non-intent classified questions grouped by keyword
        keyword_groups = {
            "价格": ["价格", "便宜", "贵", "多少钱", "优惠"],
            "物流": ["发货", "快递", "物流", "几天", "到货"],
            "质量": ["质量", "效果", "好用", "耐用"],
            "售后": ["退", "换", "售后", "保修", "维修"],
            "使用": ["怎么用", "使用", "方法", "适合"],
        }

        uncategorized = [c for c in chat_list if not c.get("intent")]
        for key, keywords in keyword_groups.items():
            matches = [
                c for c in uncategorized
                if any(kw in c.get("message", "") for kw in keywords)
            ]
            if matches:
                # Check if this category already exists
                existing = next((q for q in questions if q["category"] == key), None)
                if existing:
                    existing["count"] += len(matches)
                    existing["examples"].extend([m["message"] for m in matches[:2]])
                else:
                    questions.append({
                        "category": key,
                        "count": len(matches),
                        "percentage": round(len(matches) / len(chat_list) * 100, 1),
                        "examples": [m["message"] for m in matches[:3]],
                    })

        questions.sort(key=lambda x: x["count"], reverse=True)
        return questions

    def _identify_blockers(self, chat_list: list, sentiment_counts: dict) -> list:
        """Identify conversion blockers from chat data."""
        blockers = []

        total = sum(sentiment_counts.values()) or 1

        # Price sensitivity
        if sentiment_counts.get("犹豫", 0) / total > 0.15:
            price_keywords = ["贵", "便宜", "优惠", "价格", "打折", "划算"]
            price_chats = [
                c for c in chat_list
                if any(kw in c.get("message", "") for kw in price_keywords)
            ]
            if len(price_chats) > 3:
                blockers.append({
                    "type": "价格敏感",
                    "severity": "高" if len(price_chats) > 8 else "中",
                    "evidence_count": len(price_chats),
                    "examples": [c["message"] for c in price_chats[:3]],
                    "suggestion": "下场直播增加性价比话术，突出日均使用成本，可适当增加低价引流款",
                })

        # Quality concerns
        quality_keywords = ["质量", "效果", "真的吗", "好不好", "靠谱"]
        quality_chats = [
            c for c in chat_list
            if any(kw in c.get("message", "") for kw in quality_keywords)
        ]
        if len(quality_chats) > 5:
            blockers.append({
                "type": "质量疑虑",
                "severity": "中",
                "evidence_count": len(quality_chats),
                "examples": [c["message"] for c in quality_chats[:3]],
                "suggestion": "增加产品实测展示、用户好评晒单、权威检测报告背书",
            })

        # Trust issues
        if sentiment_counts.get("投诉", 0) > 0:
            complaint_chats = [
                c for c in chat_list
                if c.get("sentiment") == "投诉"
            ]
            blockers.append({
                "type": "信任危机",
                "severity": "高" if sentiment_counts["投诉"] >= 3 else "中",
                "evidence_count": len(complaint_chats),
                "examples": [c["message"] for c in complaint_chats[:3]],
                "suggestion": "优先解决投诉问题，直播中及时回应负面反馈，展示售后服务流程",
            })

        # Stock concerns
        stock_chats = [
            c for c in chat_list
            if any(kw in c.get("message", "") for kw in ["库存", "抢", "没货", "卖完", "售罄"])
        ]
        if len(stock_chats) > 3:
            blockers.append({
                "type": "库存担忧",
                "severity": "中",
                "evidence_count": len(stock_chats),
                "examples": [c["message"] for c in stock_chats[:3]],
                "suggestion": "实时更新库存数字，对库存紧张商品增加补货预告",
            })

        return blockers

    def _generate_suggestions(
        self, chat_list: list, blockers: list,
        sentiment_counts: dict, product_list: list,
    ) -> list:
        """Generate optimization suggestions."""
        suggestions = []

        total = sum(sentiment_counts.values()) or 1
        interest_rate = sentiment_counts.get("感兴趣", 0) / total

        # Engagement suggestions
        if interest_rate < 0.3:
            suggestions.append({
                "area": "互动提升",
                "priority": "高",
                "detail": f"感兴趣弹幕占比仅{interest_rate*100:.0f}%，建议增加互动提问频次、优化话术吸引力",
                "actions": [
                    "每5分钟安排一次互动提问或抽奖",
                    "产品介绍中增加痛点和场景化描述",
                    "使用更多提问式话术引发弹幕互动",
                ],
            })

        # Product mix suggestions
        categories = Counter(p.get("category", "") for p in product_list)
        if len(categories) < 3:
            suggestions.append({
                "area": "品类丰富度",
                "priority": "中",
                "detail": f"本场仅{len(categories)}个品类，建议增加品类多样性覆盖更多人群",
                "actions": [
                    "每场直播覆盖3-5个品类",
                    "高价品+低价引流款搭配",
                    "关注竞品直播间热门品类",
                ],
            })

        # Response speed
        suggestions.append({
            "area": "客服响应",
            "priority": "低",
            "detail": f"本场共{len(chat_list)}条弹幕，建议对价格类和库存类问题建立快捷回复模板",
            "actions": [
                "为高频问题准备模板回复",
                "价格计算类问题自动调用工具",
                "售后类问题引导至私信处理",
            ],
        })

        # Blockers-driven suggestions
        for b in blockers:
            suggestions.append({
                "area": f"转化阻碍-{b['type']}",
                "priority": b["severity"],
                "detail": b["suggestion"],
                "actions": ["参考具体建议实施"],
            })

        # Next session tips
        suggestions.append({
            "area": "节奏优化",
            "priority": "中",
            "detail": "建议下场按「引流款→利润款→爆款→利润款→福利款」排品，每品严格控制5分钟以内",
            "actions": [
                "前15分钟用低价引流款聚集人气",
                "中段推出高毛利主推款",
                "每小时安排一次限时秒杀刺激下单",
            ],
        })

        return suggestions

    def _analyze_tool_usage(self, tool_list: list) -> dict:
        """Analyze tool call statistics."""
        tool_names = [t["tool_name"] for t in tool_list]
        tool_counts = dict(Counter(tool_names))

        return {
            "total_calls": len(tool_list),
            "by_tool": tool_counts,
            "success_rate": round(
                sum(1 for t in tool_list if t.get("success")) / max(len(tool_list), 1) * 100, 1
            ),
        }

    def _plan_next_session(self, products: list, chats: list, sentiments: dict) -> list:
        """Plan product order for next session."""
        # Score products based on engagement and stock
        scored = []
        for p in products:
            score = 0
            # Products with low stock get urgency bonus
            if p["stock"] <= 100:
                score += 10
            elif p["stock"] <= 300:
                score += 5

            # Higher discount products
            original = p.get("original_price", p["price"])
            if original > 0:
                discount_pct = (original - p["price"]) / original
                score += discount_pct * 20

            # Count mentions in chats
            mentions = sum(1 for c in chats if p["name"] in c.get("message", ""))
            score += mentions * 3

            scored.append({
                "product_id": p["id"],
                "name": p["name"],
                "category": p["category"],
                "price": p["price"],
                "stock": p["stock"],
                "score": round(score, 1),
                "recommended_position": "",  # filled after sorting
            })

        scored.sort(key=lambda x: x["score"], reverse=True)

        # Assign positions based on the "引流款→利润款→爆款→利润款→福利款" framework
        if len(scored) >= 5:
            positions = ["引流款", "利润款", "爆款", "利润款", "福利款"]
            for i, item in enumerate(scored[:5]):
                item["recommended_position"] = positions[i] if i < len(positions) else f"第{i+1}位"
        else:
            for i, item in enumerate(scored):
                item["recommended_position"] = f"第{i+1}位"

        return scored[:5]

    def _build_markdown_report(
        self, session, chats, tools, products,
        sentiments, questions, blockers, suggestions, next_plan,
    ) -> str:
        """Build a full Markdown report."""
        total = sum(sentiments.values()) or 1

        md = f"""# 📊 直播复盘报告

## 基本信息
- **直播场次**: {session.get('title', 'N/A')}
- **直播状态**: {session.get('status', 'N/A')}
- **开始时间**: {session.get('start_time', 'N/A')}
- **结束时间**: {session.get('end_time', 'N/A')}
- **弹幕总数**: {len(chats)}
- **工具调用次数**: {len(tools)}
- **上架商品数**: {len(products)}

---

## 😊 弹幕情绪分析

| 情绪 | 数量 | 占比 |
|------|------|------|
| 感兴趣 | {sentiments.get('感兴趣', 0)} | {sentiments.get('感兴趣', 0)/total*100:.1f}% |
| 犹豫 | {sentiments.get('犹豫', 0)} | {sentiments.get('犹豫', 0)/total*100:.1f}% |
| 质疑 | {sentiments.get('质疑', 0)} | {sentiments.get('质疑', 0)/total*100:.1f}% |
| 投诉 | {sentiments.get('投诉', 0)} | {sentiments.get('投诉', 0)/total*100:.1f}% |
| 中性 | {sentiments.get('中性', 0)} | {sentiments.get('中性', 0)/total*100:.1f}% |

> 💡 健康直播间：感兴趣+中性占比 > 70%，投诉占比 < 5%

---

## 🔝 高频问题 TOP 10
"""

        for i, q in enumerate(questions[:10], 1):
            md += f"""### {i}. {q['category']}（{q['count']}次，{q['percentage']}%）
"""
            for ex in q.get("examples", [])[:2]:
                md += f"- 「{ex}」\n"
            md += "\n"

        md += """---

## 🚧 转化阻碍分析
"""

        if blockers:
            for b in blockers:
                md += f"""### {b['type']}（严重程度：{b['severity']}）
- **出现次数**: {b['evidence_count']}
- **典型弹幕**:
"""
                for ex in b.get("examples", [])[:3]:
                    md += f"  - 「{ex}」\n"
                md += f"- **建议**: {b['suggestion']}\n\n"
        else:
            md += "✅ 未发现明显的转化阻碍因素。\n\n"

        md += """---

## 💡 优化建议
"""

        for s in suggestions:
            md += f"""### {s['area']}（优先级：{s['priority']}）
{s['detail']}
"""
            for a in s.get("actions", []):
                md += f"- {a}\n"
            md += "\n"

        md += """---

## 🛠️ 工具调用统计
"""
        ts = self._analyze_tool_usage(tools) if tools else {"total_calls": 0, "by_tool": {}, "success_rate": 100}

        md += f"- **总调用次数**: {ts['total_calls']}\n"
        md += f"- **成功率**: {ts.get('success_rate', 100)}%\n"
        for tool, count in ts.get("by_tool", {}).items():
            md += f"- **{tool}**: {count}次\n"

        md += """

---

## 📋 下期排品建议
"""

        if next_plan:
            md += "| 顺序 | 商品 | 定位 | 价格 | 库存 |\n"
            md += "|------|------|------|------|------|\n"
            for item in next_plan:
                md += f"| {item['recommended_position']} | {item['name']} | {item['category']} | ¥{item['price']} | {item['stock']}件 |\n"

        md += f"""

---

*报告生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
*本报告由AI直播运营Agent自动生成*
"""
        return md
