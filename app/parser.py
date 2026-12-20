"""商品页文本解析器：从用户手动粘贴的文本中提取价格与库存。

合规前提（必须遵守）：
- 只解析用户主动粘贴的文本，不自动抓取、不登录账号、不绕过反爬。
- 解析结果一律标注置信度，必须由用户核对后才能录入为快照。
"""
import re

# 价格：优先带符号/标签，兜底"数字+元"
PRICE_PATTERNS = [
    (re.compile(r'[¥￥]\s*([\d,]+(?:\.\d{1,2})?)'), "high"),
    (re.compile(r'(?:价格|售价|现价|到手价|促销价|成交价|标价)\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)\s*元?'), "high"),
    (re.compile(r'([\d,]+(?:\.\d{1,2})?)\s*元'), "medium"),
]

# 库存：明确数字
STOCK_PATTERNS = [
    re.compile(r'(?:库存|现货|仅剩|剩余|可售|还有)\s*[:：]?\s*(\d+)\s*件?'),
    re.compile(r'(\d+)\s*件\s*(?:库存|现货|可售|在售)'),
]

OUT_OF_STOCK = ["缺货", "无货", "售罄", "已售完", "暂时无货", "已下架", "卖光"]
LOW_STOCK = ["仅剩", "库存紧张", "最后", "即将售罄", "所剩无几"]


def _to_number(s):
    try:
        return float(s.replace(",", ""))
    except (ValueError, AttributeError):
        return None


def parse_listing_text(text):
    """从粘贴文本解析价格/库存，返回带置信度的结果。"""
    if not text or not text.strip():
        return {"price": None, "stock": None, "price_confidence": "none",
                "stock_confidence": "none", "notes": ["文本为空"], "preview": ""}

    text = text.strip()
    price, price_conf = None, "none"
    for pattern, conf in PRICE_PATTERNS:
        m = pattern.search(text)
        if m:
            val = _to_number(m.group(1))
            if val and val > 0:
                price, price_conf = val, conf
                break

    stock, stock_conf = None, "none"
    for pattern in STOCK_PATTERNS:
        m = pattern.search(text)
        if m:
            stock = int(m.group(1))
            stock_conf = "high"
            break
    if stock is None:
        if any(w in text for w in OUT_OF_STOCK):
            stock, stock_conf = 0, "high"
        elif any(w in text for w in LOW_STOCK):
            stock_conf = "low"

    notes = []
    if price is None:
        notes.append("未识别到价格，请手动填写")
    elif price_conf == "medium":
        notes.append("价格来自'数字+元'推断，可能抓到销量等非价格数字，请核对")
    if stock is None:
        notes.append("未识别到库存，请手动填写（0 表示缺货）")
    elif stock_conf == "high" and stock == 0:
        notes.append("识别到缺货关键词，库存按 0 处理")
    notes.append("解析结果仅供参考，录入前请与商品页核对")

    return {
        "price": price,
        "stock": stock,
        "price_confidence": price_conf,
        "stock_confidence": stock_conf,
        "notes": notes,
        "preview": text[:120],
    }


if __name__ == "__main__":
    samples = [
        "连衣裙 ¥85.00 库存 5 件 已售 12 件",
        "售价：1,299元 现货充足",
        "价格 66 仅剩 3 件",
        "这款暂时无货，到货通知",
        "已售 200 件 好评 98%",
    ]
    for s in samples:
        print("输入:", s)
        print("结果:", parse_listing_text(s))
        print("-" * 50)
