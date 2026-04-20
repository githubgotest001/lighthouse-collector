# Lighthouse Collector 分布式采集系统

基于 Python FastAPI + MySQL + Node TypeScript 的分布式 Lighthouse 网页性能采集系统，支持多区域部署、任务调度、采集上报与 Core Web Vitals 分析。

## 系统架构

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              Lighthouse Collector                             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────────┐                        ┌──────────────────────────┐   │
│  │   管理后台/CLI   │  ──── HTTP + Gzip ────  │     FastAPI Server      │   │
│  └──────────────────┘                        │        (Python)         │   │
│                                                 └───────────┬────────────┘   │
│                                                             │                │
│                                                             │ MySQL          │
│                                                             ▼                │
│                                                  ┌──────────────────────┐  │
│                                                  │       MySQL DB       │  │
│                                                  │ lhr_client/task/...  │  │
│                                                  └──────────────────────┘  │
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │                      Node TypeScript Collector (分布式节点)              │  │
│  │  ┌────────────────┐  ┌────────────────┐  ┌────────────────┐         │  │
│  │  │  Singapore-01  │  │  HongKong-01   │  │   Beijing-01   │         │  │
│  │  │  MAC: XX:XX    │  │  MAC: XX:XX    │  │  MAC: XX:XX   │         │  │
│  │  └───────┬────────┘  └───────┬────────┘  └───────┬────────┘         │  │
│  │          └────────────────────┼────────────────────┘                  │  │
│  │                               │                                       │  │
│  │              HTTP/Gzip ────►  │  ◄──── 任务抢占/心跳/报告上报          │  │
│  │                               ▼                                        │  │
│  │                    ┌──────────────────────┐                           │  │
│  │                    │  Lighthouse + Chrome │                           │  │
│  │                    │    (性能数据采集)     │                           │  │
│  │                    └──────────────────────┘                           │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 目录结构

```
lighthouse-collector/
├── server/                          # Python FastAPI 服务端
│   ├── app/
│   │   ├── api/                    # API 路由 (clients, tasks, reports, analytics)
│   │   ├── models/                 # SQLAlchemy 数据模型
│   │   ├── schemas/                # Pydantic 请求/响应模型
│   │   ├── services/               # 业务逻辑层
│   │   ├── utils/                  # 工具函数 (LHR 解析, Gzip)
│   │   ├── config.py               # 配置管理 (pydantic-settings)
│   │   ├── database.py             # 数据库连接池
│   │   ├── main.py                 # FastAPI 入口 + lifespan
│   │   └── scheduler.py            # APScheduler 定时任务
│   ├── Dockerfile                  # Docker 部署配置
│   ├── requirements.txt            # Python 依赖
│   ├── TECHNICAL.md                # 技术文档
│   └── run.py                      # 启动脚本
│
├── collector/                       # Node TypeScript 采集端
│   ├── src/
│   │   ├── services/
│   │   │   ├── api.ts             # API 客户端封装
│   │   │   ├── heartbeat.ts       # 心跳服务
│   │   │   ├── task.ts            # 任务轮询
│   │   │   ├── lighthouse.ts      # Lighthouse 执行器
│   │   │   └── reporter.ts        # 报告上传
│   │   ├── utils/
│   │   │   ├── logger.ts          # Winston 日志
│   │   │   └── gzip.ts           # Gzip 压缩
│   │   ├── config.ts              # 配置管理
│   │   └── index.ts              # 主入口
│   ├── TECHNICAL.md               # 技术文档
│   ├── MANUAL.md                  # 使用手册
│   ├── ecosystem.config.js        # PM2 配置
│   └── package.json
│
└── README.md                       # 项目总览
```

## 快速开始

### 1. 服务端部署

```bash
cd server

# 安装依赖
pip install -r requirements.txt

# 配置环境变量 (.env)
# DB_HOST, DB_USER, DB_PASSWORD, DB_NAME, API_KEY 等

# Docker 部署
docker build -t lighthouse-api .
docker run -d -p 8000:8000 \
  -e DB_HOST=mysql.example.com \
  -e DB_USER=root \
  -e DB_PASSWORD=secret \
  -e DB_NAME=lighthouse \
  -e API_KEY=your-key \
  lighthouse-api

# 或直接运行
python run.py
```

### 2. 采集端部署

```bash
cd collector

# 安装依赖
npm install

# 编译 TypeScript
npm run build

# 配置环境变量 (.env)
# API_BASE_URL, API_KEY, CLIENT_NAME, CLIENT_REGION 等

# PM2 常驻运行 (推荐)
npm run pm2:start

# 或开发模式
npm run dev
```

## API 接口

### 客户端管理

| 接口 | 方法 | 描述 |
|------|------|------|
| `/api/clients/register` | POST | 注册/更新客户端 |
| `/api/clients/heartbeat` | POST | 心跳上报 |
| `/api/clients/{id}` | GET | 获取客户端详情 |
| `/api/clients/mac/{mac}` | GET | 通过 MAC 查询 |
| `/api/clients/` | GET | 客户端列表 |

### 任务管理

| 接口 | 方法 | 描述 |
|------|------|------|
| `/api/tasks/` | GET/POST | 任务列表/创建任务 |
| `/api/tasks/batch` | POST | 批量创建任务 |
| `/api/tasks/claim` | POST | 抢占任务 |
| `/api/tasks/{id}` | GET | 任务详情 |
| `/api/tasks/{id}/status` | PUT | 更新任务状态 |
| `/api/tasks/{id}/pages` | GET | 获取页面列表 |

### 报告管理

| 接口 | 方法 | 描述 |
|------|------|------|
| `/api/reports/upload` | POST | 上报 LHR 数据 |
| `/api/reports/{id}` | GET | 获取报告详情 |

### 数据分析

| 接口 | 方法 | 描述 |
|------|------|------|
| `/api/analytics/summary` | GET | 性能统计摘要 |
| `/api/analytics/trend` | GET | 性能趋势数据 |

### 系统

| 接口 | 方法 | 描述 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/` | GET | 服务信息 |

## 核心机制

### 任务锁机制
- 使用 MySQL `SELECT ... FOR UPDATE SKIP LOCKED` 实现行级锁
- 防止多节点重复采集同一任务
- 超时自动释放（默认 5 分钟）

### 客户端管理
- 以 MAC 地址为唯一标识
- 心跳保活（默认 30 秒间隔）
- 90 秒无心跳标记为离线

### 数据压缩传输
- 采集端使用 Gzip 压缩 LHR JSON
- 请求头 `Content-Encoding: gzip`
- 服务端自动解压处理

### 异常容错
- 网络错误自动重试
- Lighthouse 执行失败标记任务为 failed
- 失败任务自动重试（默认 3 次）

### 定时任务
- 重置超时任务（每 60 秒）
- 重试失败任务（每 5 分钟）
- 更新离线客户端（每 30 秒）

## 环境变量

### 服务端

| 变量名 | 必填 | 默认值 | 说明 |
|--------|------|--------|------|
| DB_HOST | 是 | - | MySQL 主机 |
| DB_PORT | 否 | 3306 | MySQL 端口 |
| DB_USER | 是 | - | 用户名 |
| DB_PASSWORD | 是 | - | 密码 |
| DB_NAME | 是 | - | 数据库名 |
| API_KEY | 是 | - | API 密钥 |
| LOG_LEVEL | 否 | INFO | 日志级别 |
| TASK_LOCK_TIMEOUT | 否 | 300 | 超时秒数 |
| HOST | 否 | 0.0.0.0 | 监听地址 |
| PORT | 否 | 8000 | 监听端口 |
| RELOAD | 否 | false | 热重载 |

### 采集端

| 变量名 | 必填 | 默认值 | 说明 |
|--------|------|--------|------|
| API_BASE_URL | 否 | localhost:8000 | 服务器地址 |
| API_KEY | 是 | - | API 密钥 |
| CLIENT_NAME | 否 | hostname | 客户端名称 |
| CLIENT_MAC | 否 | 自动获取 | MAC 地址 |
| CLIENT_REGION | 否 | Singapore | 所属区域 |
| HEARTBEAT_INTERVAL | 否 | 30000 | 心跳间隔(ms) |
| TASK_POLL_INTERVAL | 否 | 60000 | 轮询间隔(ms) |
| MAX_CONCURRENT_TASKS | 否 | 3 | 最大并发 |
| LIGHTHOUSE_TIMEOUT | 否 | 120000 | 执行超时(ms) |

## PM2 管理命令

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

## 技术栈

| 组件 | 技术选型 |
|------|----------|
| 服务端 | Python 3.11+ / FastAPI / Uvicorn |
| ORM | SQLAlchemy 2.0 / PyMySQL |
| 验证 | Pydantic v2 |
| 定时任务 | APScheduler |
| 采集端 | Node.js 18+ / TypeScript |
| 采集引擎 | Puppeteer + Lighthouse |
| 进程管理 | PM2 |
| 压缩 | Gzip |

## 文档

- [服务端技术文档](server/TECHNICAL.md) - 架构详解、核心代码、数据表结构
- [采集端技术文档](collector/TECHNICAL.md) - 架构详解、核心代码、配置参考
- [采集端使用手册](collector/MANUAL.md) - 环境要求、启动方式、注意事项
