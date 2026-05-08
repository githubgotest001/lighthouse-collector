# Lighthouse Collector

分布式 Lighthouse 网页性能采集系统。Server（Python FastAPI）负责任务调度与数据存储，Collector（Node TypeScript）分布式执行 Lighthouse 采集，支持多区域节点部署。

## 系统架构

```
┌─────────────────────────────────────────────────────────────────┐
│                         Lighthouse Collector                      │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│   管理后台/CLI  ────  HTTP  ────  FastAPI Server (Python)        │
│                                          │                       │
│                                          │ MySQL                  │
│                                          ▼                       │
│                              ┌──────────────────────┐            │
│                              │     9 张数据表        │            │
│                              │ group / group_item    │            │
│                              │ client / task / page  │            │
│                              │  raw_report           │            │
│                              │  cwv_metrics          │            │
│                              │  category_score       │            │
│                              │  audit_result         │            │
│                              │  opportunity          │            │
│                              └──────────────────────┘            │
│                                                                  │
│   Collector (分布式节点)                                          │
│   ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│   │ Singapore   │  │  HongKong   │  │  Beijing    │             │
│   │ MAC: XX:XX  │  │ MAC: XX:XX  │  │ MAC: XX:XX  │             │
│   └──────┬──────┘  └──────┬──────┘  └──────┬──────┘             │
│          └────────────────┼────────────────┘                    │
│                           │                                      │
│            抢占任务 ───►  │  ◄── 心跳 / 页面报告上报              │
│                           ▼                                      │
│                  Lighthouse + Chrome (Puppeteer)                  │
│                  performance / accessibility /                   │
│                  best-practices / seo                            │
└─────────────────────────────────────────────────────────────────┘
```

**Server APScheduler 定时任务：**
- 重置超时任务（每 60s，阈值 `TASK_LOCK_TIMEOUT`）—— 兜底处理 collector 崩溃 / 网络断开导致的卡死任务；正常长任务靠下文 page 级心跳自动续期，不会被误重置
- 重试失败任务（每 5min）
- 更新离线客户端（每 30s）

## 快速开始

### 1. 服务端部署

```bash
cd server
pip install -r requirements.txt

# 配置 .env
# DB_HOST, DB_USER, DB_PASSWORD, DB_NAME
# CMS_DB_HOST, CMS_DB_USER, CMS_DB_PASSWORD, CMS_DB_NAME
# API_KEY

python run.py
```

### 2. 采集端部署

```bash
cd collector
npm install

# 配置 .env
# API_BASE_URL, API_KEY, CLIENT_NAME, CLIENT_REGION

npm run build
npm run pm2:start   # PM2 常驻运行（推荐）
# 或
npm run dev         # 开发模式
```

### 3. 启动验证

```bash
# 检查服务端健康
curl http://localhost:8000/health

# 查看客户端列表
curl -H "X-API-Key: your-api-key" http://localhost:8000/api/clients/list
```

预期日志：

```
[INFO] Lighthouse Collector starting...
[INFO] Client ID: 1
[INFO] Client registered with server
[INFO] Starting heartbeat service
[INFO] Starting task polling service
[INFO] Collector is running. Press Ctrl+C to stop.
```

## 目录结构

```
lighthouse-collector/
├── server/                     # Python FastAPI 服务端
│   ├── app/
│   │   ├── api/               # 路由
│   │   │   ├── clients.py     #   客户端管理
│   │   │   ├── tasks.py       #   任务管理
│   │   │   ├── pages.py       #   页面管理
│   │   │   ├── reports.py     #   报告上传
│   │   │   ├── analytics.py   #   数据分析
│   │   │   └── deps.py        #   依赖注入 (DB session / API Key 验证)
│   │   ├── models/            # SQLAlchemy 模型
│   │   │   ├── client.py      #   客户端
│   │   │   ├── task.py        #   采集组 + 任务 + 页面
│   │   │   └── lighthouse_report.py  # 报告 (5 张表)
│   │   ├── schemas/           # Pydantic 请求/响应模型
│   │   ├── services/          # 业务逻辑
│   │   │   ├── client_service.py
│   │   │   ├── task_service.py
│   │   │   ├── task_group_service.py
│   │   │   └── lighthouse_service.py
│   │   ├── utils/             # 工具
│   │   │   ├── lhr_parser.py  #   LHR 解析 (提取 CWV / 分类 / 审计)
│   │   │   └── gzip_utils.py  #   Gzip 解压
│   │   ├── config.py          # pydantic-settings 配置
│   │   ├── database.py        # 数据库连接池
│   │   ├── main.py            # FastAPI 入口 + lifespan + 中间件
│   │   └── scheduler.py       # APScheduler 定时任务
│   ├── schema.sql             # 完整建表 SQL
│   ├── test_api.py            # API 测试脚本
│   └── run.py                 # 启动脚本
│
├── collector/                  # Node TypeScript 采集端
│   ├── src/
│   │   ├── index.ts           # 主入口
│   │   ├── config.ts          # 配置管理
│   │   ├── services/
│   │   │   ├── api.ts         # API 客户端封装
│   │   │   ├── heartbeat.ts   # 心跳服务
│   │   │   ├── task.ts        # 任务轮询
│   │   │   ├── lighthouse.ts  # Lighthouse 执行器
│   │   │   └── reporter.ts    # 报告上传
│   │   └── utils/
│   │       ├── gzip.ts        # Gzip 压缩
│   │       └── logger.ts      # Winston 日志封装
│   ├── ecosystem.config.js    # PM2 配置
│   └── package.json
│
└── README.md
```

## 数据模型

所有表均无外键约束，通过应用层保证数据一致性。完整建表 SQL 见 `server/schema.sql`。

### TaskGroup（采集组）— `lhr_task_group`

```python
class TaskGroup(Base):
    id = Column(BigInteger, primary_key=True)
    group_no = Column(String(24), unique=True)          # 组编号: Gyyyymmddnnn
    group_name = Column(String(200))                    # 采集组名称
    repeat_count = Column(Integer, default=1)           # 重复采集次数
    status = Column(Enum(TaskGroupStatus))              # pending / running / completed / failed
    priority = Column(Integer, default=0)               # 优先级
    device_type = Column(Enum(DeviceType))              # desktop / mobile
    throttling_profile = Column(String(20))             # 节流配置
    screen_emulation = Column(JSON)                     # 屏幕模拟配置
    created_at = Column(DateTime, default=utcnow)       # 创建时间
    completed_at = Column(DateTime)                     # 完成时间
```

### TaskGroupItem（采集组-任务映射）— `lhr_task_group_item`

```python
class TaskGroupItem(Base):
    id = Column(BigInteger, primary_key=True)
    group_no = Column(String(24))                       # 采集组编号
    task_id = Column(BigInteger)                        # 任务 ID
    task_no = Column(String(20))                        # 任务编号
    run_seq = Column(Integer)                           # 第几次采集（从 1 开始）
    created_at = Column(DateTime, default=utcnow)       # 创建时间
```

**采集组说明：** 创建采集组时会按 `repeat_count` 自动拆分出多个子任务（collector 仍按单任务串行执行）；组状态根据组内任务状态汇总刷新。

### Client（采集节点）— `lhr_client`

```python
class Client(Base):
    id = Column(BigInteger, primary_key=True)
    name = Column(String(100))                        # 节点名称
    mac_address = Column(String(17), unique=True)     # MAC 地址（唯一标识）
    region = Column(String(50), default="Singapore")  # 所属区域
    status = Column(Enum(ClientStatus))               # online / offline
    last_heartbeat = Column(DateTime)                 # 最后心跳时间
    created_at = Column(DateTime, default=utcnow)     # 注册时间
```

**注册逻辑：** 以 MAC 地址为唯一标识。MAC 已存在则更新为 ONLINE 并刷新心跳；新 MAC 则创建记录。

### Task（采集任务）— `lhr_task`

```python
class Task(Base):
    id = Column(BigInteger, primary_key=True)
    task_no = Column(String(20), unique=True)         # 任务编号: 20260417001
    task_name = Column(String(200))                   # 任务名称（可选）
    device_type = Column(Enum(DeviceType))            # desktop / mobile
    throttling_profile = Column(String(20))            # 节流配置
    screen_emulation = Column(JSON)                   # 屏幕模拟配置
    status = Column(Enum(TaskStatus))                 # 任务状态
    client_id = Column(BigInteger)                    # 执行节点 ID
    priority = Column(Integer, default=0)             # 优先级
    retry_count = Column(Integer, default=0)          # 当前重试次数
    max_retries = Column(Integer, default=3)          # 最大重试次数
    error_message = Column(Text)                      # 错误信息
    locked_at = Column(DateTime)                      # 锁定时间
    started_at = Column(DateTime)                     # 开始执行时间
    completed_at = Column(DateTime)                   # 完成时间
```

**task_no 生成规则：** `yyyymmdd + 3位序号`，每日重置从 001 开始。

> **注意：** Task 不直接持有 URL，URL 统一由 Page 表维护。创建任务时通过 `url` 字段或 `pages` 列表指定目标页面。

### Page（页面采集单元）— `lhr_page`

```python
class Page(Base):
    id = Column(BigInteger, primary_key=True)
    task_no = Column(String(20))                      # 关联任务编号
    url = Column(String(500))                         # 采集页面 URL
    page_name = Column(String(200))                   # 页面名称
    page_path = Column(String(200))                   # 页面路径
    status = Column(Enum(TaskStatus))                 # 采集状态
    client_id = Column(BigInteger)                    # 执行节点 ID
    device_type = Column(Enum(DeviceType))            # 设备类型
    lighthouse_config = Column(JSON)                  # Lighthouse 配置
    report_id = Column(BigInteger)                    # 关联报告 ID
    error_message = Column(Text)                      # 错误信息
    started_at = Column(DateTime)                     # 开始采集时间
    completed_at = Column(DateTime)                   # 完成时间
```

**说明：** 一个 Task 可包含多个 Page，每个 Page 独立执行 Lighthouse、产生独立报告。Task 状态由 Page 汇总得出（全部失败 → failed，否则 → completed）。

### 报告存储（5 张表，由 LHR 解析器自动拆分写入）

上传 Lighthouse 报告时，Server 端 `LHRParser` 自动将 LHR JSON 拆分写入以下 5 张表：

#### LhrRawReport（原始报告归档）— `lhr_raw_report`

```python
class LhrRawReport(Base):
    id = Column(BigInteger, primary_key=True)
    task_id = Column(BigInteger)                      # 关联任务 ID
    task_no = Column(String(20))                      # 关联任务编号
    client_id = Column(BigInteger)                    # 采集客户端 ID
    page_id = Column(BigInteger)                      # 关联页面 ID
    raw_report = Column(JSON)                         # 完整 Lighthouse JSON 报告
    created_at = Column(DateTime)                     # 创建时间
```

#### LhrCwvMetrics（CWV 核心指标）— `lhr_cwv_metrics`

与 `lhr_raw_report` 通过 `report_id` **1:1** 关联，冗余存储关联字段避免 JOIN 原始表。

```python
class LhrCwvMetrics(Base):
    id = Column(BigInteger, primary_key=True)
    report_id = Column(BigInteger, unique=True)       # 关联原始报告 ID
    task_id = Column(BigInteger)                      # 冗余
    task_no = Column(String(20))                      # 冗余
    client_id = Column(BigInteger)                    # 冗余
    page_id = Column(BigInteger)                      # 冗余
    performance_score = Column(Integer)               # 性能评分 (0-100)
    fcp = Column(Float)                               # First Contentful Paint (ms)
    lcp = Column(Float)                               # Largest Contentful Paint (ms)
    cls = Column(Float)                               # Cumulative Layout Shift
    ttfb = Column(Float)                              # Time to First Byte (ms)
    tbt = Column(Float)                               # Total Blocking Time (ms)
    si = Column(Float)                                # Speed Index
    tti = Column(Float)                               # Time to Interactive (ms)
    inp = Column(Float)                               # Interaction to Next Paint (ms)
    created_at = Column(DateTime)                     # 创建时间
```

#### LhrCategoryScore（分类评分）— `lhr_category_score`

每个报告每个分类一行，支持评分趋势查询。

```python
class LhrCategoryScore(Base):
    id = Column(BigInteger, primary_key=True)
    report_id = Column(BigInteger)                    # 关联原始报告 ID
    category = Column(String(30))                     # performance / accessibility / best-practices / seo
    score = Column(Float)                             # 评分 (0-1)
    score_int = Column(Integer)                       # 整数评分 (0-100)
```

#### LhrAuditResult（审计项明细）— `lhr_audit_result`

每个 audit 一行，支持审计维度细粒度查询。

```python
class LhrAuditResult(Base):
    id = Column(BigInteger, primary_key=True)
    report_id = Column(BigInteger)                    # 关联原始报告 ID
    category = Column(String(30))                     # 所属分类
    audit_id = Column(String(100))                    # 审计项标识 (如 first-contentful-paint)
    title = Column(String(200))                       # 审计项标题
    score = Column(Float)                             # 评分 (0-1, null 表示不适用)
    numeric_value = Column(Float)                     # 数值结果
    numeric_unit = Column(String(20))                 # 数值单位 (ms/element 等)
    audit_type = Column(String(20))                   # opportunity / diagnostic / informational / metric
```

#### LhrOpportunity（优化建议）— `lhr_opportunity`

存储有节省时间的 opportunity 类审计项，支持优化排序。

```python
class LhrOpportunity(Base):
    id = Column(BigInteger, primary_key=True)
    report_id = Column(BigInteger)                    # 关联原始报告 ID
    audit_id = Column(String(100))                    # 审计项标识
    title = Column(String(200))                       # 建议标题
    savings_ms = Column(Float)                        # 预估节省时间 (ms)
    savings_bytes = Column(Float)                     # 预估节省字节
```

**表关系：**

```
TaskGroup (1) ──→ (N) TaskGroupItem ──→ (1) Task
                                           │
Client (1) ────────────────────────────────┘
Task (1) ──→ (N) Page
                   │
                   ▼
             LhrRawReport (1) ──→ (1) LhrCwvMetrics
                   │
                   ├──→ (N) LhrCategoryScore
                   ├──→ (N) LhrAuditResult
                   └──→ (N) LhrOpportunity
```

## 任务执行流程

```
创建 Task（含 pages）
      ↓
Collector 抢占 Task（每次仅 1 个，FOR UPDATE SKIP LOCKED 行级锁）
      ↓
获取该 Task 关联的所有 Page
      ↓
遍历 Page → 已 completed？ → 跳过（断点续跑，避免重复采集）
           ↓ 否
           updatePageStatus(running)            ← 同时刷新 task.locked_at（心跳续期）
           → Lighthouse 采集（formFactor + screenEmulation + throttling）
           → uploadReport（含 page_id）
           → updatePageStatus(completed / failed)
      ↓
所有 Page 处理完后综合更新 Task 状态
```

**串行执行模型：** Collector 节点同一时刻只处理 1 个 task。`/api/tasks/claim` 服务端强制返回 1 条，配合 `isPolling` 信号量，节点必须等当前 task 跑到终止态（completed / failed）后才会抢下一个。需要更高吞吐通过部署更多 collector 节点解决，单节点不做并发。

**任务状态流转：**

```
pending → assigned → running → completed
              ↓              ↓
           pending ←────── failed
```

| 状态 | 说明 |
|------|------|
| pending | 等待被执行 |
| assigned | 已被节点抢占（行级锁） |
| running | 正在执行 Lighthouse |
| completed | 已完成（所有 Page 报告已上传） |
| failed | 执行失败（所有 Page 均失败） |

## API 参考

> **注意：** 代码中定义了 `verify_api_key` 依赖（通过 `X-API-Key` Header 认证），但当前路由尚未挂载该依赖。后续版本将启用。

```bash
# 当前可直接调用（无需 API Key）
curl http://localhost:8000/api/tasks/list

# 启用认证后的调用方式
curl -H "X-API-Key: your-api-key" http://localhost:8000/api/tasks/list
```

### 客户端

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/clients/register` | POST | 注册节点（MAC 唯一标识） |
| `/api/clients/heartbeat` | POST | 心跳保活 |
| `/api/clients/update` | POST | 更新节点信息 |
| `/api/clients/list` | GET | 客户端列表（支持 status 筛选） |
| `/api/clients/{id}` | GET | 客户端详情（按数字 ID） |

### 任务

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/tasks/create` | POST | 创建任务（可内嵌 pages） |
| `/api/tasks/groups/create` | POST | 创建采集组（按 repeat_count 自动生成多个子任务） |
| `/api/tasks/groups/list` | GET | 采集组列表 |
| `/api/tasks/groups/detail/{group_no}` | GET | 采集组详情（含组内子任务） |
| `/api/tasks/list` | GET | 任务列表（支持 status/client_id 筛选） |
| `/api/tasks/claim` | POST | 抢占任务（每次仅返回 1 个，强制 collector 串行处理） |
| `/api/tasks/detail/no/{task_no}` | GET | 按 task_no 查详情 |
| `/api/tasks/detail/{task_id}` | GET | 按任务数字 ID 查详情 |
| `/api/tasks/{task_no}/status` | POST | 更新任务状态（含 error_message） |
| `/api/tasks/{task_no}/pages` | GET | 获取关联页面列表 |
| `/api/tasks/import/cms-site-links` | GET | 从 CMS 数据源查询 URL 列表（按站点类型一键导入） |

### 页面

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/pages/{page_id}` | GET | 页面详情 |
| `/api/pages/{page_id}/status` | POST | 更新页面状态（status/report_id/error_message） |

#### 一键导入 URL（CMS）

`GET /api/tasks/import/cms-site-links`

用于创建采集任务前，从 CMS 数据源表 `cms_site_link` 拉取 URL 列表，前端可直接选择并导入到任务创建表单。

支持查询参数：
- `query_type`（必填，查询类型）
  - `th`：泰国站（固定 `region_id=2013897775443435522`，`language_id=2013897100913295361`）
  - `ph`：菲律宾站（固定 `region_id=2002308717926199298`，`language_id=2002301573680111618`）
  - `all`：全站（不限制 `region_id`、`language_id`）

请求示例：

```bash
curl "http://localhost:8000/api/tasks/import/cms-site-links?query_type=th"
curl "http://localhost:8000/api/tasks/import/cms-site-links?query_type=ph"
curl "http://localhost:8000/api/tasks/import/cms-site-links?query_type=all"
```

返回字段：
- `id`
- `region_id`
- `language_id`
- `url`
- `path`
- `slug`
- `url_position`
- `gen_type`

### 报告

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/reports/upload` | POST | 上报 Lighthouse 报告（支持 Gzip 自动解压） |

请求体示例：

```json
{
  "task_id": 1,
  "task_no": "20260417001",
  "client_id": 1,
  "page_id": 1,
  "report": { "/* Lighthouse JSON */": "" }
}
```

上传时 Server 自动解析 LHR，拆分写入 `lhr_raw_report`、`lhr_cwv_metrics`、`lhr_category_score`、`lhr_audit_result`、`lhr_opportunity` 五张表。

### 分析

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/analytics/summary` | GET | 统计摘要（支持 days/category/url 筛选，返回 avg/p50/p75/p95） |
| `/api/analytics/trend` | GET | 趋势数据（支持 url 筛选，按时间序列返回 CWV 指标或分类评分） |
| `/api/analytics/audit-pass-rate` | GET | 审计项通过率（支持 url 筛选） |
| `/api/analytics/pages-overview` | GET | 页面列表聚合（以 URL+device_type 分组，含环比趋势和 CWV 状态，支持排序/分页） |
| `/api/analytics/page-comparison` | GET | 单页面历史对比（同一 URL 跨任务比较，自动计算 diff） |
| `/api/analytics/page-detail/{page_id}` | GET | 页面详细报告（CWV + 分类评分 + 失败审计 + 优化建议 + CWV 评级） |
| `/api/analytics/task-comparison` | GET | 多任务横向对比（公共 URL 矩阵对比，支持区域差异分析） |
| `/api/analytics/group-overview` | GET | 采集组总览（组均值 + 基线状态 + 页面聚合） |
| `/api/analytics/group-trend` | GET | 采集组趋势（按组创建时间聚合） |
| `/api/analytics/group-comparison` | GET | 采集组横向对比（多组同 URL 对比） |
| `/api/analytics/group-pages` | GET | 组内页面集合（URL+device_type 去重） |
| `/api/analytics/group-page-comparison` | GET | 组内页面环比（当前组 vs 上一组） |
| `/api/analytics/group-page-trend` | GET | 组内页面趋势（按组时间序列） |
| `/api/analytics/group-page-sources` | GET | 组内页面数据来源（组/任务/样本明细） |

#### 分析接口参数详情

**`/api/analytics/summary`**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `days` | int | 否 | 时间范围，默认 7，1-90 |
| `category` | string | 否 | 分类筛选: performance / accessibility / best-practices / seo |
| `url` | string | 否 | 按页面 URL 筛选（精确匹配），避免跨页面混合平均 |

**`/api/analytics/trend`**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `days` | int | 否 | 时间范围，默认 7，1-90 |
| `category` | string | 否 | 分类评分趋势 |
| `url` | string | 否 | 按页面 URL 筛选，查看单页面趋势 |

**`/api/analytics/pages-overview`**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `url_keyword` | string | 否 | URL 关键词搜索 |
| `device_type` | string | 否 | desktop / mobile |
| `days` | int | 否 | 时间范围，默认 30 |
| `sort_by` | string | 否 | 排序字段: performance_score / lcp / cls 等，默认 performance_score |
| `sort_order` | string | 否 | asc / desc，默认 asc（差→好） |
| `page` | int | 否 | 页码 |
| `page_size` | int | 否 | 每页条数，默认 20 |

**`/api/analytics/page-comparison`**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `url` | string | 是 | 页面 URL（精确匹配） |
| `device_type` | string | 否 | 设备类型筛选 |
| `days` | int | 否 | 时间范围，默认 30 |
| `limit` | int | 否 | 最多返回记录数，默认 20 |

**`/api/analytics/page-detail/{page_id}`**

路径参数 `page_id` 为页面 ID。返回完整报告数据，包括：
- 页面基本信息（URL、名称、任务编号、状态等）
- CWV 核心指标（FCP、LCP、CLS、TTFB、TBT、SI、TTI、INP）
- 四大分类评分
- 失败审计项（score < 1，opportunity 类型优先排序）
- 优化建议（按 savings_ms 降序）
- CWV 评估（自动按 Google 阈值评级: good / needs-improvement / poor）

**`/api/analytics/task-comparison`**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `task_nos` | string | 是 | 逗号分隔的任务编号，如 `20260427001,20260427004` |
| `url` | string | 否 | 只对比某个 URL |
| `category` | string | 否 | 只看某个分类 |

返回多任务的公共 URL 集合，以第一个任务为基准计算 delta 差异。典型场景：对比不同区域节点采集同一批 URL 的性能差异。

### 系统

| 接口 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/` | GET | 服务信息 |

## 核心机制

### 任务锁（SKIP LOCKED + 心跳续期）

使用 MySQL `SELECT ... FOR UPDATE SKIP LOCKED` 实现行级锁，多节点并发抢占同一任务时只有一个成功，避免重复采集。

**自动续期：** Collector 每开始采集一个 page 都会调用 `POST /api/pages/{page_id}/status` 把 page 状态改为 `running`，server 端在该接口内**同步刷新所属 task 的 `locked_at`**。这样 page 切换天然成为心跳，单 page 耗时 < `TASK_LOCK_TIMEOUT`（默认 300s）即可保证长任务不被误判超时。

**兜底重置：** APScheduler 每 60s 扫描 `locked_at < now - TASK_LOCK_TIMEOUT` 的 task，将其和未完成的 page 重置为 `pending`。**已 completed 的 page 不会被重置**——这点配合 collector 的"跳过 completed page"逻辑（见下文）实现断点续跑、避免重复采集。

### 心跳保活

Collector 每 30s 上报心跳；Server 每 30s 检测，90s 无心跳则标记节点为 offline，离线节点无法抢占新任务。

### Page 级采集

一个 Task 可含多个 Page，每个 Page 独立执行 Lighthouse、产生独立报告。这是当前代码的核心设计——从"一个 Task 对应一个 Report"演进为"一个 Task 包含多个 Page，每个 Page 产生一个 Report"。

**断点续跑：** 当 collector 异常退出导致 task 被 server 重置回 `pending`、被另一节点抢到时，collector 会先用 `GET /api/tasks/{task_no}/pages` 拿全部 page，遍历时 `if (page.status === "completed") continue` 自动跳过已经成功上传过 raw_report 的 page，只重跑剩余的。避免任务重派时已采集到的数据被重复上报。

### Gzip 压缩传输

Collector 上报时 Gzip 压缩 LHR JSON，请求头 `Content-Encoding: gzip`，Server 自动解压处理。

### Lighthouse 配置兼容性

**重要：** `formFactor` 必须与 `screenEmulation.mobile` 一致（Lighthouse v11+ 校验），Chrome 启动参数不添加 `--mobile-user-agent`、`--device-scale-factor`、`--viewport-width` 等模拟参数，统一由配置控制。

**节流配置：**

| 配置名 | RTT | 吞吐量 | CPU 减速（桌面） | CPU 减速（移动） |
|--------|-----|--------|------------------|------------------|
| SimulatedSlow4G | 40ms | 1.6Mbps | 1x | 4x |
| Fast4G | 20ms | 10Mbps | 1x | 2x |
| Desktop | 20ms | 10Mbps | 1x | — |

**屏幕模拟默认值：**

| 设备类型 | width | height | deviceScaleFactor | mobile |
|----------|-------|--------|-------------------|--------|
| desktop | 1920 | 1080 | 1 | false |
| mobile | 375 | 667 | 2 | true |

## 环境变量

### Server

| 变量 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `DB_HOST` | 否 | localhost | MySQL 主机 |
| `DB_PORT` | 否 | 3306 | MySQL 端口 |
| `DB_USER` | 否 | root | 用户名 |
| `DB_PASSWORD` | 否 | (空) | 密码 |
| `DB_NAME` | 否 | auto_test | 数据库名 |
| `CMS_DB_HOST` | 否 | localhost | CMS MySQL 主机 |
| `CMS_DB_PORT` | 否 | 3306 | CMS MySQL 端口 |
| `CMS_DB_USER` | 否 | root | CMS MySQL 用户名 |
| `CMS_DB_PASSWORD` | 否 | (空) | CMS MySQL 密码 |
| `CMS_DB_NAME` | 否 | auto_test | CMS 数据库名（查询 `cms_site_link`） |
| `API_KEY` | 否 | your-secret-api-key-change-in-production | API 密钥 |
| `ROOT_PATH` | 否 | (空) | 反向代理路径（如部署在 /lhr-coll-server 下则设为 /lhr-coll-server） |
| `TASK_LOCK_TIMEOUT` | 否 | 300 | 任务锁定超时（秒） |
| `TASK_MAX_RETRIES` | 否 | 3 | 任务最大重试次数 |
| `LOG_LEVEL` | 否 | INFO | 日志级别 |
| `APP_NAME` | 否 | Lighthouse Collector API | 应用名称 |
| `APP_VERSION` | 否 | 1.0.0 | 应用版本 |

### Collector

| 变量 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `API_BASE_URL` | 否 | http://localhost:8000 | 服务器地址 |
| `API_KEY` | 否 | your-secret-api-key-change-in-production | API 密钥 |
| `CLIENT_NAME` | 否 | (hostname) | 节点名称 |
| `CLIENT_MAC` | 否 | 自动获取 | 指定 MAC 地址（优先于自动获取） |
| `CLIENT_REGION` | 否 | Singapore | 所属区域 |
| `HEARTBEAT_INTERVAL` | 否 | 30000 | 心跳间隔（ms） |
| `TASK_POLL_INTERVAL` | 否 | 60000 | 轮询间隔（ms） |
| `LIGHTHOUSE_TIMEOUT` | 否 | 120000 | Lighthouse 执行超时（ms） |
| `MAX_RETRIES` | 否 | 3 | 最大重试次数 |
| `RETRY_DELAY` | 否 | 5000 | 重试延迟（ms） |
| `CHROME_FLAGS` | 否 | --no-sandbox,--disable-dev-shm-usage,--disable-gpu | Chrome 启动参数（逗号分隔） |

配置优先级：**环境变量 > .env 文件 > 默认值**。

## 部署

### PM2（采集端，推荐）

```bash
# 启动
npm run pm2:start

# 查看日志
npm run pm2:logs

# 重启
npm run pm2:restart

# 停止
npm run pm2:stop
```

PM2 配置（ecosystem.config.js）：异常退出自动重启，最多重启 10 次，启动间隔 4s，最小运行时间 10s。

### Docker

> **待实现：** 当前项目中尚未添加 Dockerfile，以下为规划中的部署方式。

**服务端（规划）：**

```bash
cd server
docker build -t lighthouse-api .
docker run -d -p 8000:8000 \
  -e DB_HOST=mysql.example.com \
  -e DB_USER=root \
  -e DB_PASSWORD=secret \
  -e DB_NAME=lighthouse \
  -e API_KEY=your-key \
  lighthouse-api
```

**采集端（规划）：**

```bash
cd collector
docker build -t lighthouse-collector .
docker run -d \
  -e API_BASE_URL=http://server:8000 \
  -e API_KEY=your-key \
  -e CLIENT_NAME=My-Collector \
  lighthouse-collector
```

## 常见问题

**Q: Collector 启动后立即退出**

检查 API 服务器是否可达：`curl http://localhost:8000/health`，以及 API_KEY 是否正确。

**Q: 任务一直 pending，没有节点抢占**

确认节点在线且心跳正常，检查数据库中确实有待执行的 pending 任务。

**Q: Lighthouse 执行失败**

确认 Chrome 正常启动、目标 URL 可访问，查看 `logs/` 目录下的日志文件定位问题。复杂页面建议增大 `LIGHTHOUSE_TIMEOUT`。

**Q: PM2 进程不断崩溃重启**

```bash
pm2 logs lighthouse-collector --err
pm2 show lighthouse-collector
```

## 日志文件

### Server

| 文件 | 说明 |
|------|------|
| `logs/app.log` | 应用日志（由 config.LOG_FILE 控制） |

### Collector

| 文件 | 说明 |
|------|------|
| `logs/pm2-out.log` | PM2 标准输出 |
| `logs/pm2-error.log` | PM2 错误输出 |
| `logs/pm2-combined.log` | PM2 合并日志 |

## 安全建议

1. 生产环境使用强 API_KEY，定期更换
2. 限制端口暴露，只开放必要端口
3. 配置 IP 白名单
4. 定期清理或归档日志
5. 当前 `verify_api_key` 已定义但未挂载到路由，建议尽快启用 API 认证

## 技术栈

| 组件 | 技术 |
|------|------|
| 服务端 | Python 3.11+ / FastAPI / Uvicorn |
| ORM | SQLAlchemy 2.0 / PyMySQL |
| 数据验证 | Pydantic v2 / pydantic-settings |
| 定时任务 | APScheduler |
| 采集端 | Node.js 18+ / TypeScript |
| 采集引擎 | Puppeteer + Lighthouse |
| 进程管理 | PM2 |
| 压缩 | Gzip |
| 日志 (Server) | Python logging |
| 日志 (Collector) | Winston |

