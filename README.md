# GOCI — Global Open Cost Intelligence（全球开放成本与供应链智能系统）

> **核心工程原则**：先建立可信的数据基础，再建立 AI，最后建立自动化的全球供应链。不能反过来，否则 AI 只会把不完整的数据包装成看似精确的答案。
>
> **不可妥协的红线**：未知的上游必须显式标记为 `UNKNOWN`，严禁让 AI 或系统自动编造矿山、工厂、价格或供应商关系。

---

## 一、 项目定位与范围

**GOCI（Global Open Cost Intelligence）** 是一个开源、可独立验证、可审计的全球成本与供应链智能系统，旨在追踪商品与原材料从自然资源开采、加工制造到贸易运输的全链路成本与上下游关联：

* **全球覆盖**：跨国家、地区、行业与商品。
* **全链路追溯**：覆盖开采、加工、制造、贸易、运输及跨区域流转。
* **完全开源**：代码、算法、数据结构与模型配置公开透明。
* **独立验证**：每条记录均保留来源与许可信息、校验哈希（SHA-256）及审计日志，计算结果支持快照复算与核查。

---

## 二、 系统分层与技术选型

系统采用分层架构设计，第一阶段以 **SQLite + FastAPI + SQLAlchemy** 降低本地与单机部署门槛，核心实体与关系模型兼容后期向 **PostgreSQL / PostGIS** 及图谱查询演进：

| 层级 / 模块 | 技术选型 | 职责说明 |
| :--- | :--- | :--- |
| **应用与接口层** | Python + FastAPI | REST 业务接口、成本计算与溯源查询、审计日志查询 |
| **核心数据层** | SQLite（阶段一）→ PostgreSQL / PostGIS | 核心实体存储、记录哈希校验、后期扩展地理与图谱能力 |
| **数据处理与调度** | Pandas + APScheduler | 数据清洗、批量导入与定时行情/来源更新（扩展方向） |
| **AI 解析层** | 可替换的开源模型 | 需求识别、实体匹配与辅助结构化（须受可信底座与 `UNKNOWN` 约束） |
| **工程与部署** | Git + Docker | 规则与代码版本管理、可重复容器化部署 |

---

## 三、 核心数据模型（13 张核心表）

供应链不是简单的单向树，而是支持**多原料来源、多供应商、多产品、多区域多规格价格、多供应链路径**的有向无环图（DAG）：

* `data_sources`：数据来源、访问地址、许可协议、可信度评分与原始载荷哈希
* `materials`：原材料、中间品与成品目录（含规格 JSON、单位及未知占位标记）
* `resources`：自然资源（矿产、森林、油气、农林等）与地域信息
* `organizations`：企业、供应商、生产商、物流商及未知主体占位
* `facilities`：矿山、林场、油田、工厂、仓库、港口等设施
* `processes`：开采、冶炼、加工、涂布、制造等工序及产出率/加工费参数
* `supply_edges`：多对多上下游供应与转化关系边（支持路径标签 `path_tag`、路径权重 `path_share` 与验证状态 `verification_status`）
* `price_observations`：同材料在不同地区、规格、币种、含税状态与交货条件下的价格观测记录
* `transactions`：实际交易/采购记录
* `transport_routes`：跨区域运输路线、运输方式、单位运费、关税税率与附加规费
* `cost_rules`：版本化成本计算公式与规则配置
* `cost_runs`：每次成本计算的汇总结果、未知节点计数、置信度、溯源明细 JSON 与输入快照哈希
* `audit_events`：创建、导入、验证与计算等关键操作的不可篡改风格审计日志

---

## 四、 项目目录结构

```text
goci-core/
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── app/
    ├── __init__.py
    ├── main.py              # FastAPI 入口与 REST API 路由
    ├── config.py            # 环境变量与数据库连接配置
    ├── database.py          # SQLAlchemy Engine / Session 与 SQLite 外键配置
    ├── models.py            # 13 张核心实体表与 SHA-256 记录哈希工具
    ├── schemas.py           # Pydantic 请求与响应数据结构
    ├── cost_engine.py       # 多路径 DAG 成本汇总、环路截断、未知节点隔离与快照复算
    └── seed_coated_paper.py # 铜版纸多路径与显式 UNKNOWN 上游示例种子脚本
```

---

## 五、 快速开始

### 1. 本地运行（默认 SQLite）

```bash
cd goci-core
cp .env.example .env
pip install -r requirements.txt
python -m app.seed_coated_paper
uvicorn app.main:app --reload
```

服务启动后可访问交互式 API 文档：`http://127.0.0.1:8000/docs`

### 2. Docker 运行

```bash
cd goci-core
cp .env.example .env
docker compose up --build
```

### 3. 切换至 PostgreSQL

修改 `.env` 中的 `DATABASE_URL` 为 PostgreSQL 连接串（例如 `postgresql+psycopg://goci:goci@db:5432/goci`），安装对应驱动后即可复用现有 SQLAlchemy 模型。

---

## 六、 示例验证（铜版纸 `PAPER-COATED-157`）

种子脚本内置了**铜版纸（157gsm 示例）**的多路径供应链样例（木浆多路径 + 矿物填料 + 化工助剂，以及化工助剂下显式标记为 `UNKNOWN` 的未披露上游）：

1. **触发成本计算**：

```bash
curl -X POST "http://127.0.0.1:8000/cost-runs" \
  -H "Content-Type: application/json" \
  -d '{
    "run_code": "RUN-PAPER-001",
    "sku_code": "PAPER-COATED-157",
    "region_code": "CN-EAST",
    "rule_code": "DEFAULT_DAG_SUM"
  }'
```

2. **查看审计日志**：

```bash
curl "http://127.0.0.1:8000/audits"
```

---

## 七、 开源与贡献规范

* 任何新增或修改的数据、规则、价格与供应链关系均应关联可追溯的 `data_sources` 记录，并保留校验哈希与审计轨迹。
* 遇到缺失或未披露的上游链路时，请显式使用 `UNKNOWN` 状态与占位节点，不要用猜测或编造数据填充。
