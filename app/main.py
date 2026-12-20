"""小电商竞品数据巡检订阅 - 后端 API 服务。
启动：python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
"""
from datetime import datetime, timedelta
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.database import init_db, get_conn, now
from app import patrol
from app import parser

init_db()

app = FastAPI(title="竞品巡检订阅平台", version="1.0.0")


# ---------- 请求模型 ----------
class CustomerIn(BaseModel):
    name: str
    platform: str = "xianyu"
    shop_url: str = ""
    contact: str = ""
    plan: str = "trial"
    monthly_fee: float = 49.0


class ProductIn(BaseModel):
    sku: str
    title: str = ""
    url: str = ""
    is_own: int = 0
    target_price: float = None


class SnapshotIn(BaseModel):
    price: float
    stock: int = 0


class SubscribeIn(BaseModel):
    plan: str
    amount: float
    months: int = 1


class ParseIn(BaseModel):
    text: str


# ---------- 健康检查 ----------
@app.get("/api/health")
def health():
    return {"status": "ok", "time": now()}


# ---------- 客户 ----------
@app.post("/api/customers")
def create_customer(c: CustomerIn):
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO customers (name, platform, shop_url, contact, plan, monthly_fee, status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (c.name, c.platform, c.shop_url, c.contact, c.plan, c.monthly_fee, "active", now()),
    )
    cid = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": cid, "name": c.name}


@app.get("/api/customers")
def list_customers():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM customers ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------- 商品 ----------
@app.post("/api/customers/{cid}/products")
def add_product(cid: int, p: ProductIn):
    conn = get_conn()
    if not conn.execute("SELECT id FROM customers WHERE id = ?", (cid,)).fetchone():
        conn.close()
        raise HTTPException(404, "客户不存在")
    cur = conn.execute(
        "INSERT INTO products (customer_id, sku, title, url, is_own, target_price, created_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (cid, p.sku, p.title, p.url, p.is_own, p.target_price, now()),
    )
    pid = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": pid, "sku": p.sku}


@app.get("/api/customers/{cid}/products")
def list_products(cid: int):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM products WHERE customer_id = ? ORDER BY id", (cid,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------- 粘贴文本解析（不自动抓取，仅解析用户粘贴内容） ----------
@app.post("/api/parse")
def parse_text(p: ParseIn):
    return parser.parse_listing_text(p.text)


# ---------- 快照 ----------
@app.post("/api/products/{pid}/snapshots")
def add_snapshot(pid: int, s: SnapshotIn):
    conn = get_conn()
    if not conn.execute("SELECT id FROM products WHERE id = ?", (pid,)).fetchone():
        conn.close()
        raise HTTPException(404, "商品不存在")
    conn.execute(
        "INSERT INTO snapshots (product_id, price, stock, captured_at) VALUES (?,?,?,?)",
        (pid, s.price, s.stock, now()),
    )
    conn.commit()
    conn.close()
    return {"ok": True, "product_id": pid, "price": s.price, "stock": s.stock}


# ---------- 巡检 ----------
@app.post("/api/inspect/{cid}")
def run_inspect(cid: int):
    return patrol.inspect_customer(cid)


@app.get("/api/customers/{cid}/report")
def get_report(cid: int):
    return patrol.build_report(cid)


@app.get("/api/customers/{cid}/alerts")
def list_alerts(cid: int):
    conn = get_conn()
    rows = conn.execute(
        "SELECT a.*, p.sku FROM alerts a JOIN products p ON a.product_id = p.id "
        "WHERE a.customer_id = ? ORDER BY a.id DESC", (cid,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/alerts/{aid}/resolve")
def resolve(aid: int):
    return patrol.resolve_alert(aid)


# ---------- 订阅 ----------
@app.post("/api/customers/{cid}/subscribe")
def subscribe(cid: int, s: SubscribeIn):
    conn = get_conn()
    paid = now()
    expire = (datetime.now() + timedelta(days=30 * s.months)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT INTO subscriptions (customer_id, plan, amount, paid_at, expire_at) VALUES (?,?,?,?,?)",
        (cid, s.plan, s.amount, paid, expire),
    )
    conn.execute(
        "UPDATE customers SET plan = ?, status = 'active' WHERE id = ?", (s.plan, cid)
    )
    conn.commit()
    conn.close()
    return {"ok": True, "plan": s.plan, "amount": s.amount, "expire_at": expire}


@app.get("/api/customers/{cid}/subscriptions")
def list_subscriptions(cid: int):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM subscriptions WHERE customer_id = ? ORDER BY id DESC", (cid,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------- 仪表盘数据 ----------
@app.get("/api/dashboard")
def dashboard():
    conn = get_conn()
    customers = conn.execute("SELECT COUNT(*) AS n FROM customers").fetchone()["n"]
    products = conn.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]
    open_alerts = conn.execute("SELECT COUNT(*) AS n FROM alerts WHERE resolved = 0").fetchone()["n"]
    revenue = conn.execute("SELECT COALESCE(SUM(amount),0) AS s FROM subscriptions").fetchone()["s"]
    recent = conn.execute(
        "SELECT c.name, r.plan, r.amount, r.paid_at FROM subscriptions r "
        "JOIN customers c ON r.customer_id = c.id ORDER BY r.id DESC LIMIT 5"
    ).fetchall()
    conn.close()
    return {
        "customers": customers,
        "products": products,
        "open_alerts": open_alerts,
        "revenue": revenue,
        "recent_subscriptions": [dict(r) for r in recent],
    }


# ---------- 前端页面 ----------
import os
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))
