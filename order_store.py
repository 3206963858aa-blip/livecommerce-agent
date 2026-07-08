"""
Purchase / Live Stream Product backend.
Shared by PM Admin(8501) & Streamer Live Console(8502)
Support product live tag, selling point, live promotion rule
"""
import json
import logging
import sqlite3
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from threading import Lock
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)
DB_ROOT = Path(__file__).parent / "data"
_DB_PATH = DB_ROOT / "orders.db"
_write_lock = Lock()

# 订单状态枚举
class OrderStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"

FREE_SHIP_THRESHOLD = 99.0
BASE_SHIP_FEE = 8.0

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL,
    order_no        TEXT NOT NULL UNIQUE,
    status          TEXT NOT NULL DEFAULT 'pending',
    total_amount    REAL NOT NULL DEFAULT 0,
    shipping_fee    REAL NOT NULL DEFAULT 0,
    discount_amount REAL NOT NULL DEFAULT 0,
    receiver_name   TEXT DEFAULT '',
    receiver_phone  TEXT DEFAULT '',
    receiver_addr   TEXT DEFAULT '',
    note            TEXT DEFAULT '',
    paid_at         TEXT,
    shipped_at      TEXT,
    created_at      TEXT DEFAULT (datetime('now', 'localtime')),
    updated_at      TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS order_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id        INTEGER NOT NULL,
    product_id      TEXT NOT NULL,
    product_name    TEXT NOT NULL,
    unit_price      REAL NOT NULL,
    quantity        INTEGER NOT NULL DEFAULT 1,
    subtotal        REAL NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(id)
);

CREATE TABLE IF NOT EXISTS cart_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL,
    product_id      TEXT NOT NULL,
    quantity        INTEGER NOT NULL DEFAULT 1,
    added_at        TEXT DEFAULT (datetime('now', 'localtime')),
    UNIQUE(user_id, product_id)
);

-- 升级商品表：新增直播相关字段（适配直播带货Agent）
CREATE TABLE IF NOT EXISTS products (
    product_id      TEXT PRIMARY KEY,
    product_name    TEXT NOT NULL,
    img_url         TEXT NOT NULL,
    price           REAL NOT NULL,
    prime_price     REAL NOT NULL,
    stock           INTEGER NOT NULL DEFAULT 999,
    category        TEXT DEFAULT '冷冻食品',
    selling_points  TEXT NOT NULL, -- JSON 商品卖点
    promotion_rule  TEXT NOT NULL, -- JSON 直播优惠规则
    notice          TEXT NOT NULL, -- 注意事项/售后
    live_tag        TEXT DEFAULT '爆款', -- 直播标签：爆款/新品/清仓
    created_at      TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_cart_user ON cart_items(user_id);
"""

# DB 上下文管理器
class DBConnection:
    def __enter__(self):
        _write_lock.acquire()
        DB_ROOT.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        return self.conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None:
            self.conn.commit()
        else:
            self.conn.rollback()
            logger.error(f"DB transaction rollback: {exc_val}")
        self.conn.close()
        _write_lock.release()

def init_db():
    try:
        with DBConnection() as conn:
            conn.executescript(SCHEMA)
            # 预置10款直播商品（满足需求≥10个商品）
            init_products = [
                ("p001", "365 Milk & Cookies 冰淇淋三明治", "https://m.media-amazon.com/images/I/81zOQ3X+QgL._SL1500_.jpg", 5.04, 4.54, 200, "冷冻甜品",
                 json.dumps(["4支独立包装、无人工香精、牛乳基底、儿童可食用"]),
                 json.dumps(["满2件9折、满5件赠送草莓试吃装"]),
                 "零下18℃冷冻保存，开封24小时内吃完", "爆款"),
                ("p002", "有机新鲜草莓 1磅", "https://m.media-amazon.com/images/I/71YtB2sR7EL._SL1500_.jpg", 3.89, 3.50, 150, "新鲜果蔬",
                 json.dumps(["有机种植、无农残、现摘发货、酸甜多汁"]),
                 json.dumps(["3磅立减3美元，搭配冰淇淋免运费"]),
                 "收到冷藏保存，2天内食用最佳", "引流款"),
                ("p003", "JonnyPops有机彩虹水果冰棍", "https://m.media-amazon.com/images/I/71eHt60R3-L._SL1500_.jpg",7.89,7.20,80,"冷冻甜品",
                 json.dumps(["纯水果制作、无添加糖、多种口味、低脂"]),
                 json.dumps(["单买2件8.5折，直播间专属优惠券减1"]),
                 "冷冻储存，孕妇儿童均可食用", "新品"),
                ("p004", "365曲奇面团冰淇淋", "https://m.media-amazon.com/images/I/71l+o8wO3mL._SL1500_.jpg",5.32,4.80,120,"冷冻甜品",
                 json.dumps(["超大桶、曲奇碎夹心、动物奶油、无防腐剂"]),
                 json.dumps(["直播间下单送小勺，满4桶包邮"]),
                 "-18℃存放，融化后不可复冻", "爆款"),
                ("p005", "草莓口味桶装冰淇淋", "https://m.media-amazon.com/images/I/61d76uRrBcL._SL1500_.jpg",5.40,4.85,90,"冷冻甜品",
                 json.dumps(["真实草莓果肉、低糖配方、大分量家庭装"]),
                 json.dumps(["搭配任意2款冰淇淋立减2美元"]),
                 "过敏提示：含乳制品", "常规款"),
                ("p006", "有机巧克力杏仁雪糕", "https://m.media-amazon.com/images/I/7130LbF6pQL._SL1500_.jpg",6.12,5.50,70,"冷冻甜品",
                 json.dumps(["黑巧涂层、杏仁脆、有机奶源、独立单支"]),
                 json.dumps(["直播间拍5支仅20元"]),
                 "坚果过敏人群慎拍", "清仓款"),
                ("p007", "有机黄桃鲜果", "", 4.20, 3.70, 60, "新鲜果蔬",
                 json.dumps(["高甜度、软嫩果肉、现摘现发、无催熟剂"]),
                 json.dumps(["满4斤免配送费"]),
                 "常温存放1天，冷藏3天", "引流款"),
                ("p008", "YumEarth儿童水果软糖", "", 9.73,8.99,50,"零食",
                 json.dumps(["无人工色素、无麸质、低敏配方、独立小包装"]),
                 json.dumps(["2包9折，直播间赠试吃"]),
                 "3岁以上儿童食用", "新品"),
                ("p009", "365有机薄脆饼干", "", 6.50,5.80,110,"零食",
                 json.dumps(["全麦制作、无蔗糖、代餐饱腹、便携包装"]),
                 json.dumps(["满3件包邮"]),
                 "干燥避光储存", "常规款"),
                ("p010", "黑莓鲜果盒装", "", 7.10,6.30,45,"新鲜果蔬",
                 json.dumps(["花青素丰富、有机种植、榨汁直接食用"]),
                 json.dumps(["搭配草莓组合减4元"]),
                 "极易磕碰，收到及时开箱", "清仓款")
            ]
            conn.executemany("""
            INSERT OR IGNORE INTO products
            (product_id,product_name,img_url,price,prime_price,stock,category,selling_points,promotion_rule,notice,live_tag)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, init_products)
        logger.info("Order & Product DB init success")
    except Exception as e:
        logger.error(f"DB init failed: {e}", exc_info=True)

init_db()

# ====================== 商品通用接口 ======================
def get_all_products() -> List[Dict[str, Any]]:
    with DBConnection() as conn:
        rows = conn.execute("SELECT * FROM products").fetchall()
        res = []
        for r in rows:
            d = dict(r)
            d["selling_points"] = json.loads(d["selling_points"])
            d["promotion_rule"] = json.loads(d["promotion_rule"])
            res.append(d)
        return res

def get_product(product_id: str) -> Optional[Dict[str, Any]]:
    with DBConnection() as conn:
        row = conn.execute("SELECT * FROM products WHERE product_id=?", (product_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["selling_points"] = json.loads(d["selling_points"])
        d["promotion_rule"] = json.loads(d["promotion_rule"])
        return d

def update_sales(product_id: str, qty: int):
    with DBConnection() as conn:
        conn.execute("UPDATE products SET stock=stock-? WHERE product_id=?", (qty, product_id))

# 运费计算
def calc_shipping(subtotal: float) -> float:
    return 0.0 if subtotal >= FREE_SHIP_THRESHOLD else BASE_SHIP_FEE

def generate_order_no(user_id: int) -> str:
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    return f"LS{ts}{user_id:04d}"

def check_product_stock(product_id: str, need_qty: int) -> Optional[str]:
    product = get_product(product_id)
    if not product:
        return "商品不存在"
    if product["stock"] < need_qty:
        return f"库存不足，仅剩{product['stock']}件"
    return None

# ====================== 购物车、订单逻辑 ======================
def add_to_cart(user_id: int, product_id: str, quantity: int = 1) -> Dict[str, Any]:
    err = check_product_stock(product_id, quantity)
    if err:
        return {"success": False, "error": err}
    with DBConnection() as conn:
        row = conn.execute("SELECT id, quantity FROM cart_items WHERE user_id=? AND product_id=?", (user_id, product_id)).fetchone()
        if row:
            new_qty = row["quantity"] + quantity
            err_stock = check_product_stock(product_id, new_qty)
            if err_stock:
                return {"success": False, "error": f"购物车已有{row['quantity']}件，{err_stock}"}
            conn.execute("UPDATE cart_items SET quantity=? WHERE id=?", (new_qty, row["id"]))
        else:
            conn.execute("INSERT INTO cart_items (user_id, product_id, quantity) VALUES (?, ?, ?)", (user_id, product_id, quantity))
    return {"success": True, "message": "已加入购物车"}

def remove_from_cart(user_id: int, product_id: str) -> Dict[str, Any]:
    with DBConnection() as conn:
        conn.execute("DELETE FROM cart_items WHERE user_id=? AND product_id=?", (user_id, product_id))
    return {"success": True}

def update_cart_quantity(user_id: int, product_id: str, quantity: int) -> Dict[str, Any]:
    if quantity <= 0:
        return remove_from_cart(user_id, product_id)
    err = check_product_stock(product_id, quantity)
    if err:
        return {"success": False, "error": err}
    with DBConnection() as conn:
        conn.execute("UPDATE cart_items SET quantity=? WHERE user_id=? AND product_id=?", (quantity, user_id, product_id))
    return {"success": True}

def get_cart(user_id: int) -> List[Dict[str, Any]]:
    cart_list = []
    with DBConnection() as conn:
        rows = conn.execute("SELECT * FROM cart_items WHERE user_id=? ORDER BY added_at DESC", (user_id,)).fetchall()
        for r in rows:
            item = dict(r)
            product = get_product(item["product_id"])
            if product:
                item["product"] = product
                item["subtotal"] = round(product["price"] * item["quantity"], 2)
            cart_list.append(item)
    return cart_list

def get_cart_count(user_id: int) -> int:
    with DBConnection() as conn:
        row = conn.execute("SELECT COALESCE(SUM(quantity), 0) as cnt FROM cart_items WHERE user_id=?", (user_id,)).fetchone()
        return row["cnt"]

def clear_cart(user_id: int) -> None:
    with DBConnection() as conn:
        conn.execute("DELETE FROM cart_items WHERE user_id=?", (user_id,))

def get_cart_total(user_id: int) -> Dict[str, Any]:
    cart = get_cart(user_id)
    subtotal = sum(item.get("subtotal", 0) for item in cart)
    item_count = sum(item["quantity"] for item in cart)
    ship_fee = calc_shipping(subtotal)
    total = round(subtotal + ship_fee, 2)
    return {
        "item_count": item_count,
        "subtotal": round(subtotal, 2),
        "shipping_fee": ship_fee,
        "total": total,
        "items": cart,
    }

# 订单创建、查询、状态修改、统计
def create_order(user_id: int, receiver_name: str = "", receiver_phone: str = "", receiver_addr: str = "", note: str = "") -> Dict[str, Any]:
    cart = get_cart(user_id)
    if not cart:
        return {"success": False, "error": "购物车为空，无法下单"}
    for item in cart:
        prod = item.get("product")
        if not prod:
            return {"success": False, "error": f"商品[{item['product_id']}]不存在"}
        err = check_product_stock(prod["product_id"], item["quantity"])
        if err:
            return {"success": False, "error": f"{prod['product_name']}：{err}"}
    order_no = generate_order_no(user_id)
    subtotal = sum(i["product"]["price"] * i["quantity"] for i in cart)
    ship_fee = calc_shipping(subtotal)
    total_amount = subtotal + ship_fee
    try:
        with DBConnection() as conn:
            cur = conn.execute("""
                INSERT INTO orders (user_id, order_no, status, total_amount, shipping_fee,
                receiver_name, receiver_phone, receiver_addr, note, paid_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now','localtime'))
            """, (user_id, order_no, OrderStatus.PAID, total_amount, ship_fee, receiver_name, receiver_phone, receiver_addr, note))
            order_id = cur.lastrowid
            for item in cart:
                prod = item["product"]
                qty = item["quantity"]
                unit_price = prod["price"]
                sub = unit_price * qty
                conn.execute("""
                    INSERT INTO order_items (order_id, product_id, product_name, unit_price, quantity, subtotal)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (order_id, prod["product_id"], prod["product_name"], unit_price, qty, sub))
                update_sales(prod["product_id"], qty)
            conn.execute("DELETE FROM cart_items WHERE user_id=?", (user_id,))
        return {"success": True, "order_id": order_id, "order_no": order_no, "total": round(total_amount, 2), "item_count": len(cart)}
    except Exception as e:
        logger.error(f"Create order failed user:{user_id}, err:{e}", exc_info=True)
        return {"success": False, "error": "下单失败，请稍后重试"}

def get_user_orders(user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    order_list = []
    with DBConnection() as conn:
        orders_row = conn.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created_at DESC LIMIT ?", (user_id, limit)).fetchall()
        for o_row in orders_row:
            o_dict = dict(o_row)
            items = conn.execute("SELECT * FROM order_items WHERE order_id=?", (o_dict["id"],)).fetchall()
            o_dict["items"] = [dict(i) for i in items]
            order_list.append(o_dict)
    return order_list

def get_order_detail(order_id: int, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    with DBConnection() as conn:
        if user_id:
            o_row = conn.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (order_id, user_id)).fetchone()
        else:
            o_row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not o_row:
            return None
        order = dict(o_row)
        items = conn.execute("SELECT * FROM order_items WHERE order_id=?", (order_id,)).fetchall()
        order["items"] = [dict(i) for i in items]
    return order

def update_order_status(order_id: int, status: str, user_id: Optional[int] = None) -> Dict[str, Any]:
    if status not in tuple(OrderStatus):
        return {"success": False, "error": f"无效订单状态：{status}"}
    with DBConnection() as conn:
        base_sql = "UPDATE orders SET status=?, updated_at=datetime('now','localtime') "
        params = [status]
        if user_id:
            base_sql += "WHERE id=? AND user_id=?"
            params.extend([order_id, user_id])
        else:
            base_sql += "WHERE id=?"
            params.append(order_id)
        conn.execute(base_sql, params)
        if status == OrderStatus.SHIPPED:
            conn.execute("UPDATE orders SET shipped_at=datetime('now','localtime') WHERE id=?", (order_id,))
    return {"success": True}

def get_all_orders(limit: int = 50) -> List[Dict[str, Any]]:
    res = []
    with DBConnection() as conn:
        order_rows = conn.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        for r in order_rows:
            od = dict(r)
            items = conn.execute("SELECT * FROM order_items WHERE order_id=?", (od["id"],)).fetchall()
            od["items"] = [dict(i) for i in items]
            res.append(od)
    return res

def get_order_stats() -> Dict[str, Any]:
    with DBConnection() as conn:
        total_orders = conn.execute("SELECT COUNT(*) cnt FROM orders").fetchone()["cnt"]
        total_revenue = conn.execute("""
            SELECT COALESCE(SUM(total_amount),0) rev FROM orders WHERE status NOT IN (?,?)
        """, (OrderStatus.CANCELLED, OrderStatus.REFUNDED)).fetchone()["rev"]
        today_orders = conn.execute("""
            SELECT COUNT(*) cnt FROM orders WHERE date(created_at)=date('now','localtime')
        """).fetchone()["cnt"]
    return {"total_orders": total_orders, "total_revenue": round(total_revenue, 2), "orders_today": today_orders}
