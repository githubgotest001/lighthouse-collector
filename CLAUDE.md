```
# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.
```

## Lighthouse Collector 项目概览

分布式 Lighthouse 网页性能采集系统。Server（Python FastAPI）负责任务调度与数据存储，Collector（Node TypeScript）分布式执行 Lighthouse 采集，支持多区域节点部署。

## 核心架构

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
│                              │     7 张数据表        │            │
│                              │  client / task / page │            │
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

## 项目结构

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
│   │   │   ├── task.py        #   任务 + 页面
│   │   │   └── lighthouse_report.py  # 报告 (5 张表)
│   │   ├── schemas/           # Pydantic 请求/响应模型
│   │   ├── services/          # 业务逻辑
│   │   │   ├── client_service.py
│   │   │   ├── task_service.py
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

## 快速启动命令

### 服务端

```bash
cd server
pip install -r requirements.txt

# 配置 .env（DB_HOST, DB_USER, DB_PASSWORD, DB_NAME, API_KEY）
python run.py
```

### 采集端

```bash
cd collector
npm install

# 配置 .env（API_BASE_URL, API_KEY, CLIENT_NAME, CLIENT_REGION）
npm run build
npm run pm2:start   # PM2 常驻运行（推荐）
# 或
npm run dev         # 开发模式
```

### 验证启动

```bash
# 检查服务端健康
curl http://localhost:8000/health

# 查看客户端列表
curl -H "X-API-Key: your-api-key" http://localhost:8000/api/clients/list
```

## 核心数据模型

### Client（采集节点）
- 唯一标识：MAC 地址
- 状态：online / offline
- 区域：新加坡/香港/北京等

### Task（采集任务）
- task_no格式：yyyymmdd + 3位序号（每日重置）
- task_name：可选的任务名称（VARCHAR 200）
- 支持设备类型：desktop / mobile
- 状态流转：pending → assigned → running → completed / failed
- **URL 不在 Task 上**，统一由 Page 表维护

### Page（页面采集单元）
- 一个Task可包含多个Page
- 每个Page独立执行Lighthouse并生成报告
- 支持不同的设备类型和节流配置

### 报告存储（5 张表，LHR 解析器自动拆分）
- `lhr_raw_report` — 原始 LHR JSON 归档
- `lhr_cwv_metrics` — CWV 核心指标（FCP、LCP、CLS、TTFB、TBT、SI、TTI、INP），与 raw_report 1:1
- `lhr_category_score` — 四大分类评分（performance / accessibility / best-practices / seo）
- `lhr_audit_result` — 审计项明细（每个 audit 一行）
- `lhr_opportunity` — 优化建议（有节省时间的 opportunity 类审计项）

**表关系：**
```
Client (1) ──→ (N) Task (1) ──→ (N) Page
                                        │
                                        ▼
                                  LhrRawReport (1) ──→ (1) LhrCwvMetrics
                                        │
                                        ├──→ (N) LhrCategoryScore
                                        ├──→ (N) LhrAuditResult
                                        └──→ (N) LhrOpportunity
```

## 关键API端点

> **注意：** 代码中定义了 `verify_api_key` 依赖，但当前路由尚未挂载，API 暂无需认证即可调用。

### 客户端管理
- POST `/api/clients/register` - 节点注册（MAC 唯一标识）
- POST `/api/clients/heartbeat` - 心跳上报
- POST `/api/clients/update` - 更新节点信息
- GET `/api/clients/list` - 客户端列表
- GET `/api/clients/{id}` - 客户端详情

### 任务管理
- POST `/api/tasks/create` - 创建任务（可内嵌 pages）
- POST `/api/tasks/batch` - 批量创建任务
- POST `/api/tasks/claim` - 抢占任务
- GET `/api/tasks/list` - 任务列表
- GET `/api/tasks/detail/no/{task_no}` - 按 task_no 查详情
- POST `/api/tasks/{task_no}/status` - 更新任务状态
- GET `/api/tasks/{task_no}/pages` - 获取关联页面列表

### 页面管理
- GET `/api/pages/{page_id}` - 页面详情
- POST `/api/pages/{page_id}/status` - 更新页面状态

### 报告管理
- POST `/api/reports/upload` - 上报Lighthouse报告（支持Gzip，Server 自动拆分写入 5 张表）

### 数据分析
- GET `/api/analytics/summary` - 统计摘要（支持 days/category/url 筛选，返回 avg/p50/p75/p95）
- GET `/api/analytics/trend` - 趋势数据（支持 url 筛选，CWV 指标或分类评分时间序列）
- GET `/api/analytics/audit-pass-rate` - 审计项通过率（支持 url 筛选）
- GET `/api/analytics/pages-overview` - 页面列表聚合（URL+device_type 分组，含环比趋势和 CWV 状态）
- GET `/api/analytics/page-comparison` - 单页面历史对比（同 URL 跨任务比较，自动计算 diff）
- GET `/api/analytics/page-detail/{page_id}` - 页面详细报告（CWV + 分类 + 审计 + 优化建议 + CWV 评级）
- GET `/api/analytics/task-comparison` - 多任务横向对比（公共 URL 矩阵对比，支持区域差异分析）

### 系统
- GET `/health` - 健康检查
- GET `/` - 服务信息

## 核心机制

### 任务锁机制
- 使用MySQL `SELECT ... FOR UPDATE SKIP LOCKED`实现行级锁
- 避免多节点重复采集同一任务
- 超时（默认5分钟）自动释放

### 心跳保活
- Collector每30秒上报心跳
- Server每30秒检测，90秒无心跳标记为离线

### Gzip压缩传输
- Collector上报时压缩LHR JSON（Content-Encoding: gzip）
- Server自动解压处理

## 定时任务（APScheduler）

- 重置超时任务：每60秒
- 重试失败任务：每5分钟
- 更新离线客户端：每30秒

## 部署方式

### PM2（采集端）
```bash
npm run pm2:start
npm run pm2:logs
npm run pm2:restart
npm run pm2:stop
```

### Docker
> **待实现：** 当前项目中尚未添加 Dockerfile，以下为规划中的部署方式。

## 环境变量配置

### Server
```
DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, API_KEY, ROOT_PATH, TASK_LOCK_TIMEOUT, TASK_MAX_RETRIES, LOG_LEVEL, APP_NAME, APP_VERSION
```

### Collector
```
API_BASE_URL, API_KEY, CLIENT_NAME, CLIENT_MAC, CLIENT_REGION, HEARTBEAT_INTERVAL, TASK_POLL_INTERVAL, MAX_CONCURRENT_TASKS, LIGHTHOUSE_TIMEOUT, MAX_RETRIES, RETRY_DELAY, CHROME_FLAGS
```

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
