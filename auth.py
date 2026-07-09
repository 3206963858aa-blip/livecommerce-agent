"""
auth.py — Shared authentication module for Streamlit apps.
Uses hashlib (stdlib) for password hashing.
Stores users in orders.db alongside existing orders/cart tables.
"""
import hashlib
import sqlite3
from pathlib import Path

DB_ROOT = Path(__file__).parent / "data"
_DB_PATH = DB_ROOT / "orders.db"
VALID_ROLES = ("admin", "streamer", "viewer")


def _get_conn():
    """Get a WAL-mode connection with Row factory, matching order_store.py pattern."""
    conn = sqlite3.connect(str(_DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_users_table():
    """Create the users table if it does not exist.
    Safe to call multiple times (IF NOT EXISTS)."""
    conn = _get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            username    TEXT NOT NULL UNIQUE,
            password    TEXT NOT NULL,
            role        TEXT NOT NULL DEFAULT 'viewer',
            created_at  TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at  TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)
    conn.commit()
    conn.close()


def hash_password(password: str) -> str:
    """Return sha256 hex digest of password."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def register_user(username: str, password: str, role: str = "viewer") -> dict:
    """Register a new user. Returns {'success': True/False, ...}."""
    role = role.lower()
    if role not in VALID_ROLES:
        return {"success": False, "error": "无效的角色类型，可选: admin, streamer, viewer"}
    if len(username.strip()) < 2:
        return {"success": False, "error": "用户名至少2个字符"}
    if len(password) < 6:
        return {"success": False, "error": "密码至少6个字符"}

    conn = _get_conn()
    try:
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
        if existing:
            return {"success": False, "error": "用户名已存在，请直接登录"}
        hashed = hash_password(password)
        conn.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            (username.strip(), hashed, role),
        )
        conn.commit()
        return {"success": True, "username": username.strip(), "role": role}
    except Exception as e:
        return {"success": False, "error": f"注册失败: {str(e)}"}
    finally:
        conn.close()


def login_user(username: str, password: str) -> dict:
    """Verify credentials. Returns {'success': True, 'user_id': ..., 'username': ..., 'role': ...}."""
    conn = _get_conn()
    try:
        user = conn.execute(
            "SELECT id, username, password, role FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
        if not user:
            return {"success": False, "error": "用户名或密码错误"}
        if user["password"] != hash_password(password):
            return {"success": False, "error": "用户名或密码错误"}
        return {
            "success": True,
            "user_id": user["id"],
            "username": user["username"],
            "role": user["role"],
        }
    finally:
        conn.close()


# ── Shared Auth Page Renderer (used by all Streamlit apps) ──

AUTH_PAGE_CSS = """
<style>
.auth-card {
    background: #fff; border-radius: 12px;
    box-shadow: 0 2px 20px rgba(15,82,186,0.12);
    padding: 2.5rem 2rem; margin-top: 3rem; text-align: center;
    max-width: 420px; margin-left: auto; margin-right: auto;
}
.auth-card h1 { color: #0f52ba; border-left: none !important; padding-left: 0 !important;
    margin-bottom: 0.3rem; font-size: 1.6rem; }
.auth-card .subtitle { color: #888; margin-bottom: 1.2rem; font-size: 0.95rem; }
.auth-card .stButton > button {
    background: #0f52ba !important; color: #fff !important; border: none !important;
    border-radius: 8px !important; height: 42px !important; font-weight: 500 !important;
    transition: 0.2s !important;
}
.auth-card .stButton > button:hover { opacity: 0.88; transform: translateY(-1px); }
.sidebar-hide [data-testid="stSidebar"] { display: none !important; }
.sidebar-hide #MainMenu { visibility: hidden; }
.sidebar-hide footer { visibility: hidden; }
</style>
"""


def render_auth_page():
    """Render the login/register card. Call this + st.stop() when not logged in."""
    import streamlit as st

    # Hide sidebar and chrome
    st.markdown('<div class="sidebar-hide">', unsafe_allow_html=True)
    st.markdown(AUTH_PAGE_CSS, unsafe_allow_html=True)

    st.markdown('<div class="auth-card">', unsafe_allow_html=True)
    st.markdown("<h1>🎬 直播带货运营Agent</h1>", unsafe_allow_html=True)
    st.markdown('<p class="subtitle">多Agent直播电商智能运营系统</p>', unsafe_allow_html=True)

    login_tab, register_tab = st.tabs(["🔑 登录", "📝 注册"])

    with login_tab:
        username = st.text_input("用户名", key="login_username", placeholder="请输入用户名")
        password = st.text_input("密码", type="password", key="login_password", placeholder="请输入密码")
        if st.button("登 录", key="login_btn", use_container_width=True):
            if username and password:
                result = login_user(username, password)
                if result["success"]:
                    st.session_state.logged_in = True
                    st.session_state.username = result["username"]
                    st.session_state.user_role = result["role"]
                    st.session_state.user_id = result["user_id"]
                    st.rerun()
                else:
                    st.error(result["error"])
            else:
                st.error("请填写用户名和密码")

    with register_tab:
        reg_username = st.text_input("用户名", key="reg_username", placeholder="至少2个字符")
        reg_password = st.text_input("密码", type="password", key="reg_password", placeholder="至少6个字符")
        reg_role = st.selectbox(
            "角色",
            ["viewer", "streamer", "admin"],
            format_func=lambda x: {"admin": "管理员", "streamer": "主播", "viewer": "观众"}[x],
            key="reg_role",
        )
        if st.button("注 册", key="register_btn", use_container_width=True):
            if reg_username and reg_password:
                result = register_user(reg_username, reg_password, reg_role)
                if result["success"]:
                    st.success("✅ 注册成功！请切换到「登录」标签页进行登录")
                else:
                    st.error(result["error"])
            else:
                st.error("请填写用户名和密码")

    st.markdown('</div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)


def init_auth_session_state():
    """Lazy-init auth keys in st.session_state. Call once at app startup."""
    import streamlit as st
    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False
        st.session_state.username = ""
        st.session_state.user_role = ""
        st.session_state.user_id = None


def render_user_sidebar():
    """Render user info + logout button in the sidebar. Call inside with st.sidebar:."""
    import streamlit as st
    st.markdown(f"👤 **{st.session_state.username}** _({st.session_state.user_role})_")
    if st.button("🚪 退出登录", key="logout_btn", use_container_width=True):
        st.session_state.logged_in = False
        st.session_state.username = ""
        st.session_state.user_role = ""
        st.session_state.user_id = None
        st.rerun()


def check_auth():
    """Gate function: call at the top of every protected page.
    If not logged in, renders auth page and calls st.stop()."""
    import streamlit as st
    init_users_table()
    init_auth_session_state()
    if not st.session_state.logged_in:
        render_auth_page()
        st.stop()
