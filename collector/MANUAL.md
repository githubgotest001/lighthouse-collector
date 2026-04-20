# Lighthouse Collector 使用手册

## 1. 环境要求

### 1.1 硬件要求

| 资源 | 最低配置 | 推荐配置 |
|------|----------|----------|
| CPU | 2 核 | 4 核+ |
| 内存 | 2 GB | 4 GB+ |
| 磁盘 | 10 GB | 20 GB+ |
| 网络 | 10 Mbps | 50 Mbps+ |

### 1.2 软件要求

| 软件 | 版本要求 |
|------|----------|
| Node.js | >= 18.0.0 |
| npm | >= 9.0.0 |
| Chrome/Chromium | 已包含在 Puppeteer 中 |

### 1.3 依赖安装

```bash
# 进入 collector 目录
cd collector

# 安装依赖
npm install

# 安装 Chromium（Puppeteer 会自动下载）
# Windows: 需要安装 BuildTools
npm install -g windows-build-tools
```

## 2. 配置说明

### 2.1 环境变量配置

在 `collector` 目录下创建 `.env` 文件：

```bash
# 服务器配置
API_BASE_URL=http://your-server-ip:8000
API_KEY=your-api-key-here

# 客户端配置
CLIENT_NAME=My-Collector-01
CLIENT_REGION=Singapore

# 性能配置
HEARTBEAT_INTERVAL=30000
TASK_POLL_INTERVAL=60000
MAX_CONCURRENT_TASKS=3
LIGHTHOUSE_TIMEOUT=120000

# Chrome 配置
CHROME_FLAGS=--no-sandbox,--disable-dev-shm-usage,--disable-gpu
```

### 2.2 配置项详解

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| API_BASE_URL | http://localhost:8000 | API 服务器地址 |
| API_KEY | - | API 认证密钥（必填） |
| CLIENT_NAME | hostname | 客户端显示名称 |
| CLIENT_MAC | 自动获取 | MAC 地址（唯一标识） |
| CLIENT_REGION | Singapore | 所属区域 |
| HEARTBEAT_INTERVAL | 30000 | 心跳间隔（毫秒） |
| TASK_POLL_INTERVAL | 60000 | 任务轮询间隔（毫秒） |
| MAX_CONCURRENT_TASKS | 3 | 最大并发任务数 |
| LIGHTHOUSE_TIMEOUT | 120000 | Lighthouse 执行超时（毫秒） |

## 3. 启动方式

### 3.1 开发模式（使用 ts-node）

```bash
cd collector
npm run dev
```

### 3.2 生产模式（编译后运行）

```bash
cd collector

# 编译 TypeScript
npm run build

# 运行
npm start
```

### 3.3 PM2 守护进程模式（推荐）

```bash
cd collector

# 首次启动
npm run pm2:start

# 查看日志
npm run pm2:logs

# 重启
npm run pm2:restart

# 停止
npm run pm2:stop
```

### 3.4 Docker 部署

```bash
cd collector

# 构建镜像
docker build -t lighthouse-collector .

# 运行
docker run -d \
  --name lighthouse-collector \
  -e API_BASE_URL=http://server:8000 \
  -e API_KEY=your-api-key \
  -e CLIENT_NAME=My-Collector \
  lighthouse-collector
```

## 4. 启动验证

### 4.1 检查日志

启动后查看日志，确认以下信息：

```
[INFO] Lighthouse Collector starting...
[INFO] Client ID: 1
[INFO] Client registered with server
[INFO] Starting heartbeat service
[INFO] Starting task polling service
[INFO] Collector is running. Press Ctrl+C to stop.
```

### 4.2 健康检查

```bash
# 检查服务器健康状态
curl http://localhost:8000/health

# 预期响应
{"status":"healthy"}
```

### 4.3 查看客户端列表

```bash
curl -H "X-API-Key: your-api-key" http://localhost:8000/api/clients/
```

## 5. 注意事项

### 5.1 网络要求

- Collector 必须能够访问 API 服务器的 8000 端口
- Collector 必须能够访问被采集的网站 URL
- 建议使用固定 IP，便于服务器防火墙配置

### 5.2 并发控制

- `MAX_CONCURRENT_TASKS` 建议根据机器配置调整
- 内存 4GB 建议设置 1-2
- 内存 8GB+ 可设置 3-5

### 5.3 心跳机制

- 心跳间隔建议不要超过 60 秒
- 如果心跳超时 90 秒，服务器会标记客户端为离线
- 离线客户端无法抢占新任务

### 5.4 任务超时

- `LIGHTHOUSE_TIMEOUT` 默认 2 分钟
- 复杂页面建议适当增加超时时间
- 超时任务会被服务器自动重置为 pending

### 5.5 常见问题

#### Q: 启动后立即退出

**原因 1**: API 服务器无法连接

```bash
# 检查服务器是否运行
curl http://localhost:8000/health

# 检查网络连通性
ping your-server-ip
```

**原因 2**: API Key 错误

```bash
# 查看错误日志
cat logs/error.log
```

#### Q: 任务一直 pending，没有被抢占

1. 检查客户端是否在线
2. 检查心跳是否正常
3. 确认数据库中有 pending 状态的任务

#### Q: Lighthouse 执行失败

1. 检查 Chrome 是否正常启动
2. 检查目标 URL 是否可访问
3. 查看 logs/lighthouse-collector.log

#### Q: PM2 显示进程崩溃重启

```bash
# 查看详细错误
pm2 logs lighthouse-collector --err

# 检查重启次数
pm2 show lighthouse-collector
```

### 5.6 日志文件

| 文件 | 说明 |
|------|------|
| logs/combined.log | 全部日志 |
| logs/error.log | 错误日志 |
| logs/pm2-out.log | PM2 标准输出 |
| logs/pm2-error.log | PM2 错误输出 |

### 5.7 安全建议

1. **修改 API_KEY**: 生产环境必须使用强密钥
2. **限制端口**: 只开放必要端口
3. **防火墙**: 配置 IP 白名单
4. **日志**: 定期清理或归档日志

## 6. 卸载/停止

```bash
cd collector

# 停止 PM2
npm run pm2:stop

# 删除 PM2 进程
pm2 delete lighthouse-collector

# 删除所有日志
rm -rf logs/*.log
```
