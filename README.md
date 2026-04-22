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
│                                   ┌─────────────┐                │
│                                   │  4 张核心表 │                │
│                                   │ client/task │                │
│                                   │ page/report │                │
│                                   └─────────────┘                │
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
- 重置超时任务（每 60s）
- 重试失败任务（每 5min）
- 更新离线客户端（每 30s）

## 快速开始

### 1. 服务端部署

```bash
cd server
pip install -r requirements.txt

# 配置 .env
# DB_HOST, DB_USER, DB_PASSWORD, DB_NAME, API_KEY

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
│   │   ├── api/               # 路由: clients / tasks / pages / reports / analytics
│   │   ├── models/            # SQLAlchemy 模型 (client, task, page, lighthouse_report)
│   │   ├── schemas/           # Pydantic 请求/响应模型
│   │   ├── services/         # 业务逻辑 (client_service, task_service)
│   │   ├── utils/            # LHR 解析、Gzip 解压
│   │   ├── config.py         # pydantic-settings 配置
│   │   ├── database.py       # 数据库连接池
│   │   ├── main.py           # FastAPI 入口 + lifespan
│   │   └── scheduler.py       # APScheduler 定时任务
│   ├── test_api.py           # API 测试脚本
│   └── run.py                # 启动脚本
│
├── collector/                  # Node TypeScript 采集端
│   ├── src/
│   │   ├── index.ts          # 主入口
│   │   ├── config.ts         # 配置管理
│   │   └── services/
│   │       ├── api.ts        # API 客户端封装
│   │       ├── heartbeat.ts  # 心跳服务
│   │       ├── task.ts       # 任务轮询
│   │       ├── lighthouse.ts  # Lighthouse 执行器
│   │       └── reporter.ts    # 报告上传
│   ├── ecosystem.config.js   # PM2 配置
│   └── package.json
│
└── README.md
```

## 数据模型

### 4.1 Client（采集节点）

```python
class Client(Base):
    id = Column(BigInteger, primary_key=True)
    name = Column(String(100))                        # 节点名称
    mac_address = Column(String(17), unique=True)     # MAC 地址（唯一标识）
    region = Column(String(50), default="Singapore")  # 所属区域
    status = Column(Enum(ClientStatus))               # online / offline
    last_heartbeat = Column(DateTime)                 # 最后心跳时间
    created_at = Column(DateTime, default=utcnow)    # 注册时间
```

**注册逻辑：** 以 MAC 地址为唯一标识。MAC 已存在则更新为 ONLINE 并刷新心跳；新 MAC 则创建记录。

### 4.2 Task（采集任务）

```python
class Task(Base):
    id = Column(BigInteger, primary_key=True)
    task_no = Column(String(20), unique=True)         # 任务编号: 20260417001
    url = Column(String(500), nullable=False)          # 目标 URL
    device_type = Column(Enum(DeviceType))            # desktop / mobile
    throttling_profile = Column(String(20))            # 节流配置
    screen_emulation = Column(JSON)                   # 屏幕模拟配置
    status = Column(Enum(TaskStatus))                 # 任务状态
    client_id = Column(BigInteger)                    # 执行节点 ID
    priority = Column(Integer, default=0)            # 优先级
    retry_count = Column(Integer, default=0)         # 当前重试次数
    max_retries = Column(Integer, default=3)         # 最大重试次数
    error_message = Column(Text)                      # 错误信息
    locked_at = Column(DateTime)                      # 锁定时间
```

**task_no 生成规则：** `yyyymmdd + 3位序号`，每日重置从 001 开始。

### 4.3 Page（页面采集单元）

```python
class Page(Base):
    id = Column(BigInteger, primary_key=True)
    task_no = Column(String(20))                      # 关联任务编号
    url = Column(String(500))                         # 采集页面 URL
    page_name = Column(String(200))                   # 页面名称
    page_path = Column(String(200))                   # 页面路径
    status = Column(Enum(TaskStatus))                 # 采集状态
    client_id = Column(BigInteger)                    # 执行节点 ID
    device_type = Column(Enum(DeviceType))           # 设备类型
    lighthouse_config = Column(JSON)                # Lighthouse 配置
    report_id = Column(BigInteger)                    # 关联报告 ID
    error_message = Column(Text)                      # 错误信息
```

**说明：** 一个 Task 可包含多个 Page，每个 Page 独立执行 Lighthouse、产生独立报告。Task 状态由 Page 汇总得出（全部失败 → failed，否则 → completed）。

### 4.4 LighthouseReport（报告存储）

```python
class LighthouseReport(Base):
    id = Column(BigInteger, primary_key=True)
    task_id = Column(BigInteger)
    task_no = Column(String(20))
    client_id = Column(BigInteger)
    raw_report = Column(JSON)                         # 完整 LHR JSON
    performance_score = Column(Integer)              # 性能评分 0-100
    # Core Web Vitals
    fcp = Column(Float)                              # First Contentful Paint
    lcp = Column(Float)                              # Largest Contentful Paint
    cls = Column(Float)                              # Cumulative Layout Shift
    ttfb = Column(Float)                              # Time to First Byte
    fid = Column(Float)                              # First Input Delay
    tbt = Column(Float)                              # Total Blocking Time
    si = Column(Float)                               # Speed Index
    fci = Column(Float)                              # First CPU Idle
    tti = Column(Float)                              # Time to Interactive
    categories = Column(JSON)                        # 评分分类
    audits = Column(JSON)                            # 审计详情
```

## 任务执行流程

```
创建 Task（含 pages）
      ↓
Collector 抢占 Task（FOR UPDATE SKIP LOCKED，行级锁）
      ↓
获取该 Task 关联的所有 Page
      ↓
遍历 Page → updatePageStatus(running)
           → Lighthouse 采集（formFactor + screenEmulation + throttling）
           → uploadReport（含 page_id）
           → updatePageStatus(completed / failed)
      ↓
所有 Page 完成后综合更新 Task 状态
```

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

所有端点（除 `/health` 和 `/` 外）均需通过 `X-API-Key` 头认证：

```bash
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
| `/api/tasks/batch` | POST | 批量创建任务 |
| `/api/tasks/list` | GET | 任务列表（支持 status/client_id/url 筛选） |
| `/api/tasks/claim` | POST | 抢占任务 |
| `/api/tasks/detail/{id}` | GET | 按数字 ID 查详情 |
| `/api/tasks/detail/no/{task_no}` | GET | 按 task_no 查详情 |
| `/api/tasks/{task_no}/status` | POST | 更新任务状态（含 error_message） |
| `/api/tasks/{task_no}/pages` | GET | 获取关联页面列表 |

### 页面

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/pages/{page_id}` | GET | 页面详情 |
| `/api/pages/{page_id}/status` | POST | 更新页面状态（status/report_id/error_message） |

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
  "report": { /* Lighthouse JSON */ }
}
```

### 分析

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/analytics/summary` | GET | 统计摘要（支持 url/天数筛选，返回 avg/p50/p75/p95） |
| `/api/analytics/trend` | GET | 趋势数据（按时间序列返回 CWV 指标） |

### 系统

| 接口 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/` | GET | 服务信息 |

## 核心机制

### 任务锁（SKIP LOCKED）

使用 MySQL `SELECT ... FOR UPDATE SKIP LOCKED` 实现行级锁，多节点并发抢占同一任务时只有一个成功，避免重复采集。超时（默认 5 分钟）自动释放。

### 心跳保活

Collector 每 30s 上报心跳；Server 每 30s 检测，90s 无心跳则标记节点为 offline，离线节点无法抢占新任务。

### Page 级采集

一个 Task 可含多个 Page，每个 Page 独立执行 Lighthouse、产生独立报告。这是当前代码的核心设计变更——从"一个 Task 对应一个 Report"演进为"一个 Task 包含多个 Page，每个 Page 产生一个 Report"。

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
| `DB_HOST` | 是 | — | MySQL 主机 |
| `DB_PORT` | 否 | 3306 | MySQL 端口 |
| `DB_USER` | 是 | — | 用户名 |
| `DB_PASSWORD` | 是 | — | 密码 |
| `DB_NAME` | 是 | — | 数据库名 |
| `API_KEY` | 是 | — | API 密钥 |
| `HOST` | 否 | 0.0.0.0 | 监听地址 |
| `PORT` | 否 | 8000 | 监听端口 |
| `RELOAD` | 否 | false | 开发模式热重载 |
| `LOG_LEVEL` | 否 | INFO | 日志级别 |

### Collector

| 变量 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `API_BASE_URL` | 否 | localhost:8000 | 服务器地址 |
| `API_KEY` | 是 | — | API 密钥 |
| `CLIENT_NAME` | 否 | hostname | 节点名称 |
| `CLIENT_MAC` | 否 | 自动获取 | MAC 地址 |
| `CLIENT_REGION` | 否 | Singapore | 所属区域 |
| `HEARTBEAT_INTERVAL` | 否 | 30000 | 心跳间隔（ms） |
| `TASK_POLL_INTERVAL` | 否 | 60000 | 轮询间隔（ms） |
| `MAX_CONCURRENT_TASKS` | 否 | 3 | 最大并发任务数 |
| `LIGHTHOUSE_TIMEOUT` | 否 | 120000 | Lighthouse 执行超时（ms） |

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

### Docker（服务端）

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

### Docker（采集端）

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

确认 Chrome 正常启动、目标 URL 可访问，查看 `logs/lighthouse-collector.log` 定位问题。复杂页面建议增大 `LIGHTHOUSE_TIMEOUT`。

**Q: PM2 进程不断崩溃重启**

```bash
pm2 logs lighthouse-collector --err
pm2 show lighthouse-collector
```

## 日志文件

| 文件 | 说明 |
|------|------|
| `logs/combined.log` | 全部日志 |
| `logs/error.log` | 错误日志 |
| `logs/pm2-out.log` | PM2 标准输出 |
| `logs/pm2-error.log` | PM2 错误输出 |

## 安全建议

1. 生产环境使用强 API_KEY，定期更换
2. 限制端口暴露，只开放必要端口
3. 配置 IP 白名单
4. 定期清理或归档日志

## 技术栈

| 组件 | 技术 |
|------|------|
| 服务端 | Python 3.11+ / FastAPI / Uvicorn |
| ORM | SQLAlchemy 2.0 / PyMySQL |
| 数据验证 | Pydantic v2 |
| 定时任务 | APScheduler |
| 采集端 | Node.js 18+ / TypeScript |
| 采集引擎 | Puppeteer + Lighthouse |
| 进程管理 | PM2 |
| 压缩 | Gzip |
