from .discount import calculate_discount
from .inventory import check_inventory
from .recommend import recommend_products, search_product
from .shipping import get_shipping_info

__all__ = [
    "calculate_discount",
    "check_inventory",
    "recommend_products",
    "search_product",
    "get_shipping_info",
]


# Tool definitions for LLM function calling
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "calculate_discount",
            "description": "计算商品的优惠后价格，支持满减、折扣和优惠券叠加",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "商品ID"},
                    "quantity": {"type": "integer", "description": "购买数量，默认为1", "default": 1},
                    "coupon_code": {"type": "string", "description": "优惠券代码，可选"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_inventory",
            "description": "查询商品的实时库存状态",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "商品ID"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_products",
            "description": "根据用户画像、预算和品类推荐合适的商品",
            "parameters": {
                "type": "object",
                "properties": {
                    "user_tags": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "用户标签，如年龄、性别、偏好等",
                    },
                    "budget": {"type": "number", "description": "预算上限，可选"},
                    "category": {"type": "string", "description": "品类筛选，可选"},
                },
                "required": ["user_tags"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_product",
            "description": "按关键词搜索商品",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "搜索关键词"},
                    "category": {"type": "string", "description": "品类筛选，可选"},
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_shipping_info",
            "description": "查询商品的物流信息（运费和时效）",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "商品ID"},
                    "region": {"type": "string", "description": "配送区域，如北京、上海、新疆等", "default": "默认"},
                },
                "required": ["product_id"],
            },
        },
    },
]
