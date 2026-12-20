# 竞品巡检订阅平台 · MVP

OPC 一人公司「服务线」后端平台：给小电商卖家提供**竞品价格 / 库存异常巡检订阅**。
纯 Python + SQLite，零配置、全免费、电脑上即可运行。

## 能跑通的商业闭环

```
新建客户 → 添加竞品 SKU → 录入两次快照 → 自动巡检 → 生成告警报告 → 登记订阅收款
```

- **卖什么**：每周竞品价格 / 库存 / 改价异常巡检报告（不是卖表格文件）
- **客户**：闲鱼 / 淘宝 / 抖音小店的小卖家
- **定价**：体验版 ¥49 / 标准版 ¥199 月 / 深度版 ¥299 月（详见本项目上层方案文档）
- **本平台作用**：客户管理、SKU 管理、快照存储、异常检测、报告生成、订阅记账

## 本地启动

```bash
# 1. 进入项目目录
cd patrol-platform

# 2. 安装依赖（仅首次）
python -m pip install -r requirements.txt

# 3. 启动服务
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 4. 浏览器打开
http://127.0.0.1:8000
```

数据库会在首次启动时自动创建于 `data/patrol.db`，无需手动建表。

## API 一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| POST | `/api/customers` | 新建客户 |
| GET | `/api/customers` | 客户列表 |
| POST | `/api/customers/{cid}/products` | 添加监控 SKU |
| GET | `/api/customers/{cid}/products` | SKU 列表 |
| POST | `/api/products/{pid}/snapshots` | 录入价格 / 库存快照 |
| POST | `/api/inspect/{cid}` | 运行巡检并生成报告 |
| GET | `/api/customers/{cid}/report` | 获取巡检报告 |
| GET | `/api/customers/{cid}/alerts` | 告警列表 |
| POST | `/api/alerts/{aid}/resolve` | 标记告警已处理 |
| POST | `/api/customers/{cid}/subscribe` | 登记订阅收款 |
| GET | `/api/customers/{cid}/subscriptions` | 订阅记录 |
| GET | `/api/dashboard` | 仪表盘汇总数据 |

### 快速验证（curl）

```bash
# 建客户
curl -X POST http://127.0.0.1:8000/api/customers -H "Content-Type: application/json" -d '{"name":"测试客户","platform":"xianyu"}'
# 加 SKU（客户 id 换成实际的）
curl -X POST http://127.0.0.1:8000/api/customers/1/products -H "Content-Type: application/json" -d '{"sku":"SKU-001","target_price":100}'
# 录两次快照
curl -X POST http://127.0.0.1:8000/api/products/1/snapshots -H "Content-Type: application/json" -d '{"price":100,"stock":5}'
curl -X POST http://127.0.0.1:8000/api/products/1/snapshots -H "Content-Type: application/json" -d '{"price":85,"stock":0}'
# 巡检（应产生降价 15% + 缺货告警）
curl -X POST http://127.0.0.1:8000/api/inspect/1
```

## 异常检测规则

| 规则 | 阈值 | 告警级别 |
|---|---|---|
| 竞品降价 | ≥10% | 高 |
| 竞品涨价 | ≥8% | 中 |
| 竞品缺货 | 有货 → 0 | 中 |
| 竞品补货 | 0 → 有货 | 低 |
| 自家定价高于竞品 | ≥5% | 高 |

阈值在 `app/patrol.py` 顶部常量中调整。

## 免费部署到公网（Render，点选式）

仓库里已内置 `render.yaml` 蓝图，按下面 5 步点完即可拿到一个 `onrender.com` 的公网网址：

1. 打开 https://dashboard.render.com → 注册/登录（可用 GitHub 账号直接登录）。
2. 点 **New → Blueprint** → 连接 GitHub 仓库 `Ronaldo777siu/patrol-platform`。
3. Render 会自动识别根目录的 `render.yaml`，确认服务名 `patrol-platform`、计划 **Free**，点 **Apply**。
4. 等 2-5 分钟构建完成，状态变 **Live**，复制顶部 `https://patrol-platform-xxxx.onrender.com` 地址。
5. 打开 `你的地址/api/health` 看到 `{"status":"ok"}` 即部署成功；直接打开根路径就是仪表盘。

> 备选：若不想用蓝图，也可 **New → Web Service** 手动建：Runtime=Python，Build=`pip install -r requirements.txt`，Start=`uvicorn app.main:app --host 0.0.0.0 --port $PORT`，Plan=Free。

**免费层真实限制（2026-12 核实，务必知悉）**：
- 每月 750 实例小时，够一个服务全天开；但**闲置 15 分钟自动休眠**，首个访客唤醒约 30-60 秒，属正常现象。
- **SQLite 是本地文件，免费层无持久磁盘**：服务重启 / 重新部署后 `data/patrol.db` 会丢失，客户与快照数据归零。
- 因此部署版**只适合做演示 / 给客户看界面 / 跑通验证**；正式存客户数据请接免费 Postgres（Render 自带免费 Postgres 30 天后过期，或 Neon 免费层长期可用），把 `database.py` 的连接改为环境变量里的数据库 URL。
- Railway / Fly.io 对新账号已无实用免费层，不建议作为零成本方案。

## 合规边界

- 不登录客户店铺账号、不使用自动化脚本抓取、不做站外引流
- 快照数据由人工录入或客户授权提供
- 客户数据本地存储，不对外传播

## 目录结构

```
patrol-platform/
├── app/
│   ├── __init__.py
│   ├── main.py        # FastAPI 入口与 API
│   ├── database.py    # SQLite 建表与连接
│   └── patrol.py      # 异常检测引擎
├── static/
│   └── index.html     # 内嵌仪表盘
├── data/              # SQLite 数据库（.gitignore 排除）
├── requirements.txt
├── .gitignore
└── README.md
```
