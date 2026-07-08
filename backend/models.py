"""
Pydantic models for API requests/responses and internal data structures.
"""
from pydantic import BaseModel, Field
from typing import Optional, Any
from datetime import datetime
from enum import Enum


# ── Enums ──

class Sentiment(str, Enum):
    INTERESTED = "感兴趣"
    HESITANT = "犹豫"
    DOUBTFUL = "质疑"
    COMPLAINT = "投诉"
    NEUTRAL = "中性"


class SessionStatus(str, Enum):
    PENDING = "pending"
    LIVE = "live"
    ENDED = "ended"


class ScriptType(str, Enum):
    OPENING = "开场"
    PRODUCT_INTRO = "产品介绍"
    PROMOTION = "促销提醒"
    INTERACTION = "互动提问"
    CLOSING = "收尾"


class AgentType(str, Enum):
    HOST = "主播"
    CUSTOMER_SERVICE = "客服"
    FIELD_CONTROL = "场控"
    COMPLIANCE = "合规审查"


# ── Product Models ──

class DiscountRule(BaseModel):
    type: str = "满减"  # 满减, 折扣
    threshold: float = 0.0
    reduce: float = 0.0
    discount_rate: Optional[float] = None
    coupons: list[str] = []


class ProductBase(BaseModel):
    name: str
    category: str
    selling_points: list[str] = []
    price: float
    original_price: float
    discount_rule: DiscountRule = DiscountRule()
    stock: int = 0
    target_audience: list[str] = []
    precautions: str = ""
    image_url: str = ""


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    selling_points: Optional[list[str]] = None
    price: Optional[float] = None
    original_price: Optional[float] = None
    discount_rule: Optional[DiscountRule] = None
    stock: Optional[int] = None
    target_audience: Optional[list[str]] = None
    precautions: Optional[str] = None
    image_url: Optional[str] = None


class Product(ProductBase):
    id: int
    created_at: str = ""
    updated_at: str = ""

    class Config:
        from_attributes = True


# ── Session Models ──

class SessionCreate(BaseModel):
    title: str
    product_ids: list[int] = []
    audience_profile: str = ""


class Session(BaseModel):
    id: int
    title: str
    product_ids: list[int] = []
    status: SessionStatus = SessionStatus.PENDING
    audience_profile: str = ""
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    created_at: str = ""

    class Config:
        from_attributes = True


# ── Chat Models ──

class ChatMessage(BaseModel):
    session_id: int
    user_name: str = ""
    message: str


class ChatResponse(BaseModel):
    id: int
    session_id: int
    user_name: str
    message: str
    sentiment: str = "中性"
    intent: str = ""
    response: str
    tool_calls: list[dict] = []
    is_objection: bool = False
    timestamp: str
    agent_type: str = ""


# ── Script Models ──

class ScriptRequest(BaseModel):
    session_id: int
    script_type: ScriptType
    product_id: Optional[int] = None
    audience_profile: str = ""
    style: str = "亲切自然"


class ScriptResponse(BaseModel):
    script_type: str
    content: str
    product_name: Optional[str] = None


# ── Tool Models ──

class DiscountRequest(BaseModel):
    product_id: int
    quantity: int = 1
    coupon_code: Optional[str] = None


class DiscountResult(BaseModel):
    product_name: str
    unit_price: float
    quantity: int
    original_total: float
    discount_detail: list[dict]
    final_price: float
    saved: float
    coupon_applied: Optional[str] = None


class InventoryRequest(BaseModel):
    product_id: int


class InventoryResult(BaseModel):
    product_name: str
    stock: int
    status: str  # "充足", "紧张", "售罄"


class RecommendRequest(BaseModel):
    user_tags: list[str] = []
    budget: Optional[float] = None
    category: Optional[str] = None
    session_id: Optional[int] = None


class RecommendResultItem(BaseModel):
    id: int
    name: str
    price: float
    category: str
    match_reason: str


class RecommendResult(BaseModel):
    recommendations: list[RecommendResultItem]


class ShippingRequest(BaseModel):
    product_id: int
    region: str = "默认"


class ShippingResult(BaseModel):
    product_name: str
    shipping_cost: float
    free_shipping_threshold: float
    estimated_days: str
    is_free: bool


# ── Report Models ──

class ReviewReport(BaseModel):
    id: int
    session_id: int
    generated_at: str
    total_chats: int
    high_freq_questions: list[dict]
    conversion_blockers: list[dict]
    suggestions: list[dict]
    sentiment_distribution: dict
    tool_call_stats: dict
    full_report: str = ""
    next_plan: str = ""


class NextPlanRequest(BaseModel):
    session_id: int


class NextPlanResponse(BaseModel):
    recommended_order: list[dict]
    pacing_suggestions: str
    reasoning: str


# ── Orchestration Models ──

class OrchestratorInput(BaseModel):
    session_id: int
    message: Optional[str] = None
    request_type: str = "chat"  # chat, script, control
    script_type: Optional[ScriptType] = None
    product_id: Optional[int] = None
    audience_profile: str = ""
    style: str = "亲切自然"


class OrchestratorOutput(BaseModel):
    response: str
    agent_trace: list[str] = []
    tool_calls: list[dict] = []
    sentiment: str = "中性"
    is_objection: bool = False
    compliance_passed: bool = True
    compliance_notes: str = ""
