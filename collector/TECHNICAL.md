# Lighthouse Collector 技术文档

## 1. 技术架构

### 1.1 系统概述

Lighthouse Collector 是一个分布式网页性能数据采集系统，由以下两个核心组件构成：

| 组件 | 技术栈 | 职责 |
|------|--------|------|
| **Server** | Python + FastAPI + MySQL | API 服务、任务调度、数据存储 |
| **Collector** | Node.js + TypeScript + Puppeteer | 分布式采集节点、执行 Lighthouse |

```
┌──────────────────────────────────────────────────────────────────┐
│                          Server (Python)                          │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐         │
│  │ Clients  │  │  Tasks   │  │ Reports  │  │Analytics │         │
│  │   API    │  │   API    │  │   API    │  │   API    │         │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └──────────┘         │
│       │             │            │                               │
│  ┌────▼─────────────▼────────────▼───────┐                      │
│  │            MySQL Database             │                      │
│  │  (clients, tasks, reports 表)           │                      │
│  └───────────────────────────────────────┘                      │
│                                                                  │
│  ┌─────────────────────────────────────────┐                     │
│  │         APScheduler (定时任务)           │                     │
│  │  - 重置超时任务 (每 60s)                  │                     │
│  │  - 重试失败任务 (每 5min)                 │                     │
│  │  - 更新离线客户端 (每 30s)                │                     │
│  └─────────────────────────────────────────┘                     │
└──────────────────────────────────────────────────────────────────┘
           ▲                    ▲                    ▲
           │                    │                    │
    ┌──────┴─────┐       ┌──────┴─────┐       ┌──────┴─────┐
    │ Collector  │       │ Collector  │       │ Collector  │
    │  (Node.js) │       │  (Node.js) │       │  (Node.js) │
    │ Singapore  │       │   HongKong │       │  Beijing   │
    └────────────┘       └────────────┘       └────────────┘
```

### 1.2 Collector 架构

```
collector/
├── src/
│   ├── index.ts          # 主入口，初始化客户端
│   ├── config.ts         # 配置管理
│   ├── services/
│   │   ├── api.ts        # API 客户端封装
│   │   ├── heartbeat.ts   # 心跳服务
│   │   ├── task.ts        # 任务轮询服务
│   │   ├── lighthouse.ts  # Lighthouse 执行器
│   │   └── reporter.ts    # 报告上传服务
│   └── utils/
│       ├── logger.ts     # Winston 日志
│       └── gzip.ts       # Gzip 压缩工具
├── ecosystem.config.js    # PM2 配置
└── package.json
```

## 2. 核心代码解释

### 2.1 主入口 (index.ts)

主入口负责整体初始化流程：

```typescript
// 关键流程
async function main() {
    // 1. 注册客户端到服务器（获取 client_id）
    await registerClient();

    // 2. 启动心跳（告知服务器仍在线）
    startHeartbeat();

    // 3. 启动任务轮询（定时拉取待执行任务）
    startTaskPolling(handleTasks);

    // 4. 启动健康检查循环
    healthCheckLoop();
}
```

**关键设计：**
- `registerClient()` 成功后，服务器返回的 `client_id` 会保存到 `config.client.id`
- 心跳和任务轮询是独立的 `setInterval` 循环，互不影响
- 进程信号处理 (`SIGINT/SIGTERM`) 确保优雅退出

### 2.2 配置管理 (config.ts)

配置优先级：**环境变量 > .env 文件 > 默认值**

```typescript
// 关键配置项
export const config = {
    api: {
        baseUrl: process.env.API_BASE_URL || "http://localhost:8000",
        apiKey: process.env.API_KEY || "your-secret-api-key-change-in-production",
    },
    client: {
        id: null,                    // 服务器动态分配
        name: process.env.CLIENT_NAME || hostname,   // 客户端名称
        mac_address: process.env.CLIENT_MAC || mac,   // MAC 地址（唯一标识）
        region: process.env.CLIENT_REGION || "Singapore",
    },
    collector: {
        heartbeatInterval: 30000,     // 心跳间隔 30s
        taskPollInterval: 60000,      // 任务轮询间隔 60s
        maxConcurrentTasks: 3,        // 最大并发任务数
        lighthouseTimeout: 120000,   // Lighthouse 超时 2min
    }
}
```

### 2.3 API 客户端 (services/api.ts)

封装与服务器通信的核心逻辑：

```typescript
class ApiClient {
    // 注册客户端（以 MAC 地址为唯一标识）
    async registerClient(): Promise<ClientInfo> {
        // 发送: { name, mac_address, region }
        // 接收: { id, name, status, ... }
    }

    // 心跳（保持在线状态）
    async heartbeat(): Promise<void> {
        // 发送: { mac_address }
    }

    // 抢占任务（使用 FOR UPDATE SKIP LOCKED 防止竞争）
    async claimTasks(count: number): Promise<Task[]> {
        // 发送: { client_id, count }
        // 接收: 待执行的任务列表
    }

    // 上传 Lighthouse 报告
    async uploadReport(data: ReportUploadData): Promise<void> {
        // 发送: { task_id, task_no, client_id, report }
    }
}
```

### 2.4 心跳服务 (services/heartbeat.ts)

```typescript
export async function startHeartbeat(): Promise<void> {
    const sendHeartbeat = async () => {
        await apiClient.heartbeat();  // 发送心跳到服务器
    };

    await sendHeartbeat();  // 立即发送一次
    // 之后每 30s 发送一次（可配置）
    heartbeatInterval = setInterval(sendHeartbeat, config.collector.heartbeatInterval);
}
```

**服务器端逻辑：**
- 心跳超时 90s 无响应 → 标记为 `offline`
- 离线客户端无法抢占新任务

### 2.5 任务轮询 (services/task.ts)

```typescript
export async function pollTasks(): Promise<Task[]> {
    if (isPolling) return [];  // 防止重复轮询
    isPolling = true;
    try {
        // 向服务器抢占任务
        const tasks = await apiClient.claimTasks(config.collector.maxConcurrentTasks);
        if (tasks.length > 0) {
            await taskCallback(tasks);  // 执行任务回调
        }
        return tasks;
    } finally {
        isPolling = false;
    }
}
```

### 2.6 Lighthouse 执行器 (services/lighthouse.ts)

Lighthouse API 签名：`lighthouse(url, flags, config, page)`。**关键设计：配置必须通过 `config` 参数（第三个参数）传入，而非展开到 `flags` 中**，否则 Lighthouse 内部的 `lighthouse:default` 配置合并会导致 `formFactor` 与 `screenEmulation.mobile` 不一致的校验错误。

```typescript
export async function runLighthouseSimple(url: string, task?: Task) {
    // 1. 获取/复用浏览器实例
    const browserInstance = await getBrowser(task);

    // 2. 构建配置（由 generateLighthouseConfig 统一处理）
    const lighthouseConfig = task
      ? generateLighthouseConfig(task)
      : {
          extends: "lighthouse:default",
          settings: {
            onlyCategories: ["performance", "accessibility", "best-practices", "seo"],
            disableFullPageScreenshot: true,
            formFactor: "desktop",
            screenEmulation: { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false, disabled: false },
          },
        };

    // 3. 记录生效配置（供调试）
    const commandStr = buildLighthouseCommand(url, task, lighthouseConfig);
    logger.info(`Lighthouse config:\n${commandStr}`);

    // 4. 通过 config 参数传入（重要！不展开到 flags）
    const result = await lighthouse(
      url,
      { port: parseInt(new URL(browserInstance.wsEndpoint()!).port, 10), output: "json", logLevel: "info" },
      lighthouseConfig,
    );

    return result.lhr;
}
```

**Chrome 启动参数：**
```typescript
// 不添加任何 viewport/device-scale-factor 等模拟参数
// 由 Lighthouse 的 screenEmulation 配置统一控制
["--headless", "--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
```

### 2.7 任务处理流程 (index.ts)

```typescript
async function processTask(task: Task): Promise<void> {
    try {
        // 1. 更新任务状态为 running
        await apiClient.updateTaskStatus(task.id, "running");

        // 2. 执行 Lighthouse 采集
        const report = await runLighthouseSimple(task.url, task);

        // 3. 上传报告（服务端写入数据库后更新状态）
        await uploadReportUncompressed(task.id, task.task_no, report);

        // 4. 更新任务状态为 completed（服务端上传接口已由服务端自动完成，
        //    此处由 collector 端主动再更新一次确保一致性）
        await apiClient.updateTaskStatus(task.id, "completed");
    } catch (error) {
        // 失败时更新状态为 failed
        await apiClient.updateTaskStatus(task.id, "failed", error.message);
    }
}
```

**注意：** 任务状态的 `running→completed` 更新由 collector 端主动调用（`processTask`），`reports.py` 中的更新逻辑仅作保险兜底，防止 collector 端上报失败时状态不一致。

## 3. 数据模型

### 3.1 任务状态流转

```
pending → assigned → running → completed
              ↓              ↓
           pending ←────── failed
```

| 状态 | 说明 |
|------|------|
| pending | 等待被执行 |
| assigned | 已被客户端抢占（行级锁） |
| running | 正在执行 Lighthouse |
| completed | 已完成（报告已上传） |
| failed | 执行失败（错误信息记录） |

### 3.2 Lighthouse 配置生成

```typescript
export function generateLighthouseConfig(task: Task): LighthouseConfig {
    return {
        extends: "lighthouse:default",
        settings: {
            onlyCategories: ["performance", "accessibility", "best-practices", "seo"],
            formFactor: task.device_type || "desktop",
            throttlingMethod: "simulate",
            throttling: getThrottlingConfig(task.throttling_profile, task.device_type),
            // screenEmulation.mobile 必须与 formFactor 一致（Lighthouse v11+ 校验）
            screenEmulation: task.screen_emulation
                ? { ...task.screen_emulation, mobile: task.device_type === "mobile", disabled: false }
                : getDefaultScreenEmulation(task.device_type),
            disableFullPageScreenshot: true,
        }
    };
}
```

**节流配置：**

| 配置名 | RTT | 吞吐量 | CPU 减速 |
|--------|-----|--------|----------|
| SimulatedSlow4G (桌面) | 40ms | 1.6Mbps | 1x |
| SimulatedSlow4G (移动) | 150ms | 1.6Mbps | 4x |
| Fast4G (桌面) | 20ms | 10Mbps | 1x |
| Fast4G (移动) | 40ms | 10Mbps | 2x |
| Desktop | 20ms | 10Mbps | 1x |

**屏幕模拟默认值：**

| 设备类型 | width | height | deviceScaleFactor | mobile |
|----------|-------|--------|-------------------|--------|
| desktop | 1920 | 1080 | 1 | false |
| mobile | 375 | 667 | 2 | true |

## 4. PM2 部署配置

```javascript
module.exports = {
  apps: [{
    name: "lighthouse-collector",
    script: "./dist/index.js",
    cwd: "./",
    autorestart: true,         // 异常退出自动重启
    max_restarts: 10,          // 最多重启 10 次
    min_uptime: "10s",         // 启动后至少运行 10s 才算成功
    restart_delay: 4000,        // 重启间隔 4s
    env: {
      NODE_ENV: "production",
      API_BASE_URL: "http://localhost:8000",
      API_KEY: "your-secret-api-key",
      CLIENT_NAME: "Singapore-Collector-01",
      CLIENT_REGION: "Singapore",
      HEARTBEAT_INTERVAL: "30000",
      TASK_POLL_INTERVAL: "60000",
      MAX_CONCURRENT_TASKS: "3",
    },
    error_file: "./logs/pm2-error.log",
    out_file: "./logs/pm2-out.log",
  }]
};
```

## 5. 环境变量参考

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| API_BASE_URL | http://localhost:8000 | 服务器地址 |
| API_KEY | your-secret-api-key... | API 密钥 |
| CLIENT_NAME | hostname | 客户端名称 |
| CLIENT_MAC | 自动获取 | MAC 地址 |
| CLIENT_REGION | Singapore | 所属区域 |
| HEARTBEAT_INTERVAL | 30000 | 心跳间隔(ms) |
| TASK_POLL_INTERVAL | 60000 | 任务轮询间隔(ms) |
| MAX_CONCURRENT_TASKS | 3 | 最大并发任务数 |
| LIGHTHOUSE_TIMEOUT | 120000 | Lighthouse 超时(ms) |
