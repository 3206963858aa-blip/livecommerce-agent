# 🎬 直播带货运营Agent

面向直播电商的智能运营Agent系统，支持**多Agent协作**（主播/场控/客服/合规审查）、**工具调用**（优惠计算/库存查询/商品推荐）、**弹幕情绪分析**和**复盘报告生成**。

## 🏗️ 系统架构

```
livecommerce-agent/
├── backend/                    # FastAPI 后端
│   ├── main.py                 # API路由 + 服务入口
│   ├── database.py             # SQLite 数据层
│   ├── models.py               # Pydantic 数据模型
│   ├── agents/                 # 多Agent系统
│   │   ├── base.py             # Agent基类 (LLM + Function Calling)
│   │   ├── host_agent.py       # 主播Agent — 话术生成
│   │   ├── customer_service.py # 客服Agent — 弹幕问答
│   │   ├── field_control.py    # 场控Agent — 节奏情绪监控
│   │   ├── compliance.py       # 合规审查Agent
│   │   └── orchestrator.py     # 多Agent编排器
│   ├── tools/                  # 可调用工具
│   │   ├── discount.py         # 优惠计算
│   │   ├── inventory.py        # 库存查询
│   │   ├── recommend.py        # 商品推荐
│   │   └── shipping.py         # 物流查询
│   ├── scripts/generator.py    # 话术模板生成器
│   └── reports/reviewer.py     # 复盘报告生成
├── frontend/app.py             # Streamlit 前端UI
├── data/                       # 种子数据
│   ├── products.json           # 12个商品
│   ├── bullet_chats.json       # 55条模拟弹幕
│   └── user_profiles.json      # 5种用户画像
└── requirements.txt
```

## 🚀 快速启动

### 1. 安装依赖
```bash
cd livecommerce-agent
pip install -r requirements.txt
```

### 2. 设置环境变量（可选）
```bash
# 使用真实LLM时设置
export OPENAI_API_KEY="your-api-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"  # 或其他兼容服务
export LLM_MODEL="gpt-4o-mini"
```

> **注意**：系统内置了 Fallback 机制，即使没有 LLM API Key 也能使用基于模板的话术生成和规则匹配的客服回复。

### 3. 初始化数据库 + 启动后端
```bash
python -m backend.database   # 初始化数据库 + 导入种子商品
python -m backend.main       # 启动 FastAPI (http://localhost:8000)
```

### 4. 启动前端
```bash
streamlit run frontend/app.py
```

然后访问 http://localhost:8501

## 📖 使用流程

### Tab 1: 📦 商品管理
- 查看所有12个种子商品
- 按品类/关键词筛选
- 库存状态监控（充足/紧张/售罄）
- 添加新商品

### Tab 2: 🎬 直播模拟
1. **创建直播场次**：选择商品、目标观众、话术风格
2. **生成话术**：开场 → 产品介绍 → 促销提醒 → 互动提问 → 收尾
3. **弹幕互动**：
   - 手动输入弹幕 → Agent 自动回答
   - 快捷模拟弹幕（从55条预设弹幕中选择）
   - 自动模拟（批量发送10条弹幕）
4. **Agent响应**包含：情绪标签、异议检测、工具调用、合规审查

### Tab 3: 📊 复盘报告
- 选择已结束的场次
- 查看情绪分布图表
- 高频问题Top 10
- 转化阻碍分析（价格敏感/质量疑虑/信任危机）
- 优化建议
- 下期排品顺序建议
- 下载完整 Markdown 报告

### Tab 4: ⚙️ 设置
- LLM API 配置
- 数据库管理
- 工具函数独立测试（无需LLM）

## 🎭 多Agent协作流程

```
弹幕输入 → 情绪分类(客服Agent) → 意图路由 →
  ├─ 普通问答 → 客服Agent回答
  ├─ 需工具 → 调用 Function Call → 格式化答案
  └─ 异议/投诉 → 异议处理策略
→ 合规审查Agent过滤 → 输出 + 日志记录
```

## 🛠️ 内置工具（Function Calling）

| 工具 | 功能 | 参数 |
|------|------|------|
| `calculate_discount` | 计算优惠后价格 | product_id, quantity, coupon_code |
| `check_inventory` | 查询库存状态 | product_id |
| `recommend_products` | 基于画像推荐 | user_tags[], budget, category |
| `search_product` | 关键词搜索商品 | keyword, category |
| `get_shipping_info` | 物流信息查询 | product_id, region |

## 📊 数据规模

- **商品**: 12个（美妆/食品/数码/家居/服饰）
- **模拟弹幕**: 55条（覆盖价格/规格/售后/适用/投诉/推荐）
- **用户画像**: 5种（精致白领/学生党/宝妈/银发族/数码极客）
- **情绪标签**: 5类（感兴趣/犹豫/质疑/投诉/中性）

## ⚠️ 合规特性

内置合规审查Agent自动过滤：
- 绝对化用语（"最低价""全网第一"等）
- 虚假功效宣传
- 虚假价格误导
- 竞品恶意贬低

## 📝 许可

本项目仅用于学习和演示目的。
