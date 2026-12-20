"""巡检引擎：对比两次快照，检测价格/库存异常，生成巡检报告。"""
from app.database import get_conn, now

# 异常阈值
PRICE_DROP_PCT = 0.10   # 竞品降价 >= 10% 视为需跟进
PRICE_UP_PCT = 0.08     # 竞品涨价 >= 8% 视为机会
UNDERCUT_PCT = 0.05     # 自家价高于竞品 >= 5% 视为定价风险


def _latest_two(product_id):
    conn = get_conn()
    rows = conn.execute(
        "SELECT price, stock, captured_at FROM snapshots "
        "WHERE product_id = ? ORDER BY id DESC LIMIT 2",
        (product_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def inspect_customer(customer_id):
    """对某客户的所有监控商品跑一次巡检，写入 alerts，返回报告。"""
    conn = get_conn()
    products = conn.execute(
        "SELECT * FROM products WHERE customer_id = ?", (customer_id,)
    ).fetchall()
    conn.close()

    new_alerts = []
    for p in products:
        snaps = _latest_two(p["id"])
        if len(snaps) < 2:
            continue  # 至少需要两次快照才能对比
        prev, cur = snaps[1], snaps[0]

        # 价格变动
        if prev["price"] > 0:
            change = (cur["price"] - prev["price"]) / prev["price"]
            if change <= -PRICE_DROP_PCT:
                msg = f'{p["sku"]} 竞品降价 {abs(change)*100:.1f}%（¥{prev["price"]:.0f}→¥{cur["price"]:.0f}），建议跟进调价'
                new_alerts.append((customer_id, p["id"], "price_drop", msg, "high"))
            elif change >= PRICE_UP_PCT:
                msg = f'{p["sku"]} 竞品涨价 {change*100:.1f}%（¥{prev["price"]:.0f}→¥{cur["price"]:.0f}），可考虑提价'
                new_alerts.append((customer_id, p["id"], "price_up", msg, "medium"))

        # 库存变化
        if prev["stock"] > 0 and cur["stock"] == 0:
            msg = f'{p["sku"]} 竞品缺货，是抢单窗口'
            new_alerts.append((customer_id, p["id"], "out_of_stock", msg, "medium"))
        elif prev["stock"] == 0 and cur["stock"] > 0:
            msg = f'{p["sku"]} 竞品补货 {cur["stock"]} 件，注意竞争'
            new_alerts.append((customer_id, p["id"], "back_in_stock", msg, "low"))

        # 自家定价对比（若有 target_price）
        own = p["target_price"]
        if own and cur["price"] > 0 and own > cur["price"] * (1 + UNDERCUT_PCT):
            msg = f'{p["sku"]} 自家定价¥{own:.0f}高于竞品¥{cur["price"]:.0f}超5%，存在定价劣势'
            new_alerts.append((customer_id, p["id"], "own_overpriced", msg, "high"))

    # 写入 alerts
    conn = get_conn()
    for a in new_alerts:
        conn.execute(
            "INSERT INTO alerts (customer_id, product_id, alert_type, message, severity, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (a[0], a[1], a[2], a[3], a[4], now()),
        )
    conn.commit()
    conn.close()

    return build_report(customer_id, len(new_alerts))


def build_report(customer_id, new_count=0):
    """生成客户巡检报告：未处理告警 + 统计。"""
    conn = get_conn()
    customer = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    alerts = conn.execute(
        "SELECT a.*, p.sku FROM alerts a JOIN products p ON a.product_id = p.id "
        "WHERE a.customer_id = ? AND a.resolved = 0 "
        "ORDER BY CASE a.severity WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, a.id DESC",
        (customer_id,),
    ).fetchall()
    prod_count = conn.execute(
        "SELECT COUNT(*) AS n FROM products WHERE customer_id = ?", (customer_id,)
    ).fetchone()["n"]
    conn.close()

    return {
        "customer_id": customer_id,
        "customer": customer["name"] if customer else "未知",
        "monitored_skus": prod_count,
        "new_alerts": new_count,
        "open_alerts": len(alerts),
        "high": sum(1 for a in alerts if a["severity"] == "high"),
        "top_issues": [dict(a) for a in alerts[:5]],
    }


def resolve_alert(alert_id):
    conn = get_conn()
    conn.execute("UPDATE alerts SET resolved = 1 WHERE id = ?", (alert_id,))
    conn.commit()
    conn.close()
    return {"resolved": alert_id}
