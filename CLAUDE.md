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

## 项目结构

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
- 支持设备类型：desktop / mobile
- 状态流转：pending → assigned → running → completed / failed

### Page（页面采集单元）
- 一个Task可包含多个Page
- 每个Page独立执行Lighthouse并生成报告
- 支持不同的设备类型和节流配置

### LighthouseReport（报告存储）
- 包含完整LHR JSON
- 提取核心Web Vitals指标（FCP、LCP、CLS、TTFB等）
- 性能评分：0-100分

## 关键API端点

所有API（除/health和/外）均需X-API-Key认证：

### 客户端管理
- POST `/api/clients/register` - 节点注册
- POST `/api/clients/heartbeat` - 心跳上报
- GET `/api/clients/list` - 客户端列表

### 任务管理
- POST `/api/tasks/create` - 创建任务
- POST `/api/tasks/claim` - 抢占任务
- GET `/api/tasks/list` - 任务列表
- POST `/api/tasks/{task_no}/status` - 更新任务状态

### 页面管理
- POST `/api/pages/{page_id}/status` - 更新页面状态

### 报告管理
- POST `/api/reports/upload` - 上报Lighthouse报告（支持Gzip）

### 数据分析
- GET `/api/analytics/summary` - 统计摘要（avg/p50/p75/p95）
- GET `/api/analytics/trend` - 趋势数据（时间序列CWV指标）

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

## 环境变量配置

### Server
```
DB_HOST, DB_USER, DB_PASSWORD, DB_NAME, API_KEY, HOST, PORT, RELOAD, LOG_LEVEL
```

### Collector
```
API_BASE_URL, API_KEY, CLIENT_NAME, CLIENT_REGION, HEARTBEAT_INTERVAL, TASK_POLL_INTERVAL, MAX_CONCURRENT_TASKS, LIGHTHOUSE_TIMEOUT
```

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
