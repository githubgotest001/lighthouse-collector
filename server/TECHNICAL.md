# Lighthouse Collector Server 技术文档

## 1. 技术架构

### 1.1 系统概述

Lighthouse Collector Server 是整个分布式采集系统的核心服务，负责：

| 职责 | 说明 |
|------|------|
| 客户端管理 | 注册、心跳、在线状态管理 |
| 任务调度 | 创建、分配、状态跟踪 |
| 报告存储 | Lighthouse 报告接收与解析 |
| 定时任务 | 超时重置、失败重试、离线检测 |
| 数据分析 | 性能数据统计与分析 |

### 1.2 技术栈

| 层级 | 技术选型 |
|------|----------|
| Web 框架 | FastAPI + Uvicorn |
| 数据库 | MySQL + SQLAlchemy |
| 定时任务 | APScheduler |
| 数据验证 | Pydantic v2 |
| 日志 | Python logging |

### 1.3 架构图

```
┌────────────────────────────────────────────────────────────────────────┐
│                           Lighthouse Collector API                       │
├────────────────────────────────────────────────────────────────────────┤
│                                                                        │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │                         API 路由层                               │  │
│  ├─────────────┬─────────────┬──────────────┬─────────────────────┤  │
│  │  /clients  │   /tasks    │   /reports   │     /analytics      │  │
│  └──────┬──────┴──────┬──────┴───────┬──────┴──────────┬──────────┘  │
│         │              │              │                 │              │
│  ┌──────▼──────────────▼──────────────▼─────────────────▼──────────┐  │
│  │                       服务层 (Services)                           │  │
│  ├─────────────────┬─────────────────┬─────────────────────────────┤  │
│  │ ClientService   │  TaskService    │    LighthouseService       │  │
│  │ - register     │  - create       │    - parse_report          │  │
│  │ - heartbeat    │  - claim        │    - extract_metrics       │  │
│  │ - get_by_id    │  - update       │                            │  │
│  └─────────────────┴─────────────────┴─────────────────────────────┘  │
│                                                                        │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │                     APScheduler (定时任务)                         │  │
│  ├─────────────────┬─────────────────┬─────────────────────────────┤  │
│  │ reset_timeout  │ retry_failed    │ update_offline_clients     │  │
│  │ (每 60s)       │ (每 5min)       │ (每 30s)                   │  │
│  └─────────────────┴─────────────────┴─────────────────────────────┘  │
│                                                                        │
├────────────────────────────────────────────────────────────────────────┤
│                           MySQL Database                               │
│  ┌──────────────┬──────────────┬──────────────┬──────────────────┐   │
│  │  lhr_client │   lhr_task   │  lhr_report  │     lhr_page     │   │
│  └──────────────┴──────────────┴──────────────┴──────────────────┘   │
└────────────────────────────────────────────────────────────────────────┘
```

## 2. 核心代码解释

### 2.1 应用入口 (main.py)

使用 FastAPI 的 lifespan 机制管理应用生命周期：

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时执行
    logger.info("Starting Lighthouse Collector API...")
    init_db()              # 初始化数据库表
    init_scheduler()       # 启动定时任务
    yield                  # 应用运行中
    # 关闭时执行
    shutdown_scheduler()
    logger.info("Shutting down...")

app = FastAPI(lifespan=lifespan)
```

### 2.2 数据库模型 (models/)

#### 2.2.1 Client 模型

```python
class Client(Base):
    """客户端/采集节点"""
    id = Column(BigInteger, primary_key=True)          # 自增 ID
    name = Column(String(100))                        # 客户端名称
    mac_address = Column(String(17), unique=True)     # MAC 地址（唯一标识）
    region = Column(String(50), default="Singapore")  # 所属区域
    status = Column(Enum(ClientStatus))               # online/offline
    last_heartbeat = Column(DateTime)                 # 最后心跳时间
    created_at = Column(DateTime, default=utcnow)    # 注册时间
```

#### 2.2.2 Task 模型

```python
class Task(Base):
    """采集任务"""
    id = Column(BigInteger, primary_key=True)
    task_no = Column(String(20), unique=True)         # 任务编号: 20260417001
    url = Column(String(500), nullable=False)          # 目标 URL
    device_type = Column(Enum(DeviceType))            # desktop/mobile
    throttling_profile = Column(String(20))            # 节流配置
    screen_emulation = Column(JSON)                   # 屏幕模拟配置
    status = Column(Enum(TaskStatus))                 # 任务状态
    client_id = Column(BigInteger)                    # 执行客户端 ID
    retry_count = Column(Integer, default=0)         # 重试次数
    max_retries = Column(Integer, default=3)         # 最大重试次数
    priority = Column(Integer, default=0)            # 优先级
```

#### 2.2.3 LighthouseReport 模型

```python
class LighthouseReport(Base):
    """Lighthouse 报告"""
    id = Column(BigInteger, primary_key=True)
    task_id = Column(BigInteger)                      # 关联任务 ID
    task_no = Column(String(20))                      # 关联任务编号
    client_id = Column(BigInteger)                    # 采集客户端 ID
    raw_report = Column(JSON)                         # 完整报告 JSON
    performance_score = Column(Integer)               # 性能评分 0-100
    # Core Web Vitals
    fcp = Column(Float)                               # First Contentful Paint
    lcp = Column(Float)                               # Largest Contentful Paint
    cls = Column(Float)                               # Cumulative Layout Shift
    ttfb = Column(Float)                              # Time to First Byte
    fid = Column(Float)                               # First Input Delay
    tbt = Column(Float)                              # Total Blocking Time
    si = Column(Float)                               # Speed Index
```

### 2.3 服务层 (services/)

#### 2.3.1 ClientService

客户端注册与心跳管理：

```python
class ClientService:
    @staticmethod
    def register(db, client_data: ClientCreate) -> Tuple[Client, bool]:
        """
        以 MAC 地址为唯一标识注册客户端
        - 如果 MAC 已存在，更新状态为 ONLINE
        - 如果是新客户端，创建记录
        """
        existing = db.query(Client).filter(
            Client.mac_address == client_data.mac_address
        ).first()
        
        if existing:
            existing.status = ClientStatus.ONLINE
            existing.last_heartbeat = datetime.utcnow()
            return existing, False  # 已存在
        else:
            client = Client(...)
            db.add(client)
            return client, True  # 新创建

    @staticmethod
    def heartbeat(db, mac_address: str) -> Optional[Client]:
        """更新客户端心跳时间"""
        client = db.query(Client).filter(
            Client.mac_address == mac_address
        ).first()
        if client:
            client.last_heartbeat = datetime.utcnow()
        return client
```

#### 2.3.2 TaskService

任务创建与抢占：

```python
class TaskService:
    @staticmethod
    def generate_task_no(db) -> str:
        """
        生成任务编号: yyyymmdd + 3位序号
        每日重置，从 001 开始
        """
        today = date.today().strftime("%Y%m%d")
        # 查询今天最大序号...
        return f"{today}001"

    @staticmethod
    def claim_tasks(db, client_id: int, count: int) -> Tuple[List[Task], List[Page]]:
        """
        使用 FOR UPDATE SKIP LOCKED 抢占任务
        防止多个客户端同时抢占同一任务
        """
        result = db.execute(text("""
            SELECT id FROM lhr_task
            WHERE status = 'pending'
            ORDER BY priority DESC, created_at ASC
            LIMIT :count
            FOR UPDATE SKIP LOCKED
        """), {"count": count})
        
        task_ids = [row[0] for row in result]
        # 更新任务状态为 ASSIGNED...
```

### 2.4 API 路由 (api/)

#### 2.4.1 客户端 API

| 端点 | 方法 | 说明 |
|------|------|------|
| /api/clients/register | POST | 注册/更新客户端 |
| /api/clients/heartbeat | POST | 发送心跳 |
| /api/clients/{id} | GET | 获取客户端详情 |
| /api/clients/mac/{mac} | GET | 通过 MAC 查询 |
| /api/clients/ | GET | 列表查询 |

#### 2.4.2 任务 API

| 端点 | 方法 | 说明 |
|------|------|------|
| /api/tasks/ | POST | 创建任务 |
| /api/tasks/batch | POST | 批量创建 |
| /api/tasks/claim | POST | 抢占任务 |
| /api/tasks/{id} | GET | 获取详情 |
| /api/tasks/{id}/status | PUT | 更新状态 |
| /api/tasks/{id}/pages | GET | 获取页面列表 |
| /api/tasks/ | GET | 列表查询 |

#### 2.4.3 报告 API

| 端点 | 方法 | 说明 |
|------|------|------|
| /api/reports/upload | POST | 上传 Lighthouse 报告 |
| /api/reports/{id} | GET | 获取报告详情 |

### 2.5 定时任务 (scheduler.py)

```python
def init_scheduler():
    # 1. 重置超时任务（每 60 秒）
    scheduler.add_job(
        reset_timeout_tasks_job,
        trigger=IntervalTrigger(seconds=60),
        id="reset_timeout_tasks",
    )
    
    # 2. 重试失败任务（每 5 分钟）
    scheduler.add_job(
        retry_failed_tasks_job,
        trigger=IntervalTrigger(minutes=5),
        id="retry_failed_tasks",
    )
    
    # 3. 更新离线客户端（每 30 秒）
    scheduler.add_job(
        update_offline_clients_job,
        trigger=IntervalTrigger(seconds=30),
        id="update_offline_clients",
    )
```

**超时重置逻辑：**
```python
def reset_timeout_tasks_job():
    # 查找超过 300 秒未完成的任务
    threshold = datetime.utcnow() - timedelta(seconds=300)
    db.query(Task).filter(
        Task.status.in_([ASSIGNED, RUNNING]),
        Task.locked_at < threshold
    ).update({
        "status": PENDING,
        "client_id": None,
        "locked_at": None,
    })
```

### 2.6 报告解析 (utils/lhr_parser.py)

```python
class LHRParser:
    """Lighthouse Report 解析器"""
    
    @staticmethod
    def parse(raw_report: Dict) -> Dict:
        """提取核心性能指标"""
        categories = raw_report.get("categories", {})
        audits = raw_report.get("audits", {})
        
        return {
            "performance_score": int(categories["performance"]["score"] * 100),
            "fcp": audits["first-contentful-paint"]["numericValue"],
            "lcp": audits["largest-contentful-paint"]["numericValue"],
            "cls": audits["cumulative-layout-shift"]["numericValue"],
            # ... 更多指标
        }
```

## 3. 数据表结构

### 3.1 lhr_client 表

```sql
CREATE TABLE lhr_client (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    name VARCHAR(100),
    mac_address VARCHAR(17) UNIQUE,
    region VARCHAR(50) DEFAULT 'Singapore',
    status ENUM('online', 'offline') DEFAULT 'offline',
    last_heartbeat DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_mac (mac_address),
    INDEX idx_status (status)
);
```

### 3.2 lhr_task 表

```sql
CREATE TABLE lhr_task (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    task_no VARCHAR(20) UNIQUE,
    url VARCHAR(500) NOT NULL,
    device_type ENUM('desktop', 'mobile') DEFAULT 'desktop',
    throttling_profile VARCHAR(20) DEFAULT 'SimulatedSlow4G',
    screen_emulation JSON,
    priority INT DEFAULT 0,
    status ENUM('pending', 'assigned', 'running', 'completed', 'failed'),
    client_id BIGINT,
    retry_count INT DEFAULT 0,
    max_retries INT DEFAULT 3,
    error_message TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    locked_at DATETIME,
    started_at DATETIME,
    completed_at DATETIME,
    INDEX idx_status (status),
    INDEX idx_client (client_id),
    INDEX idx_url (url(255))
);
```

### 3.3 lhr_report 表

```sql
CREATE TABLE lhr_report (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    task_id BIGINT NOT NULL,
    task_no VARCHAR(20) NOT NULL,
    client_id BIGINT NOT NULL,
    raw_report JSON NOT NULL,
    performance_score INT,
    fcp FLOAT, lcp FLOAT, cls FLOAT,
    ttfb FLOAT, fid FLOAT, tbt FLOAT,
    si FLOAT, fci FLOAT, tti FLOAT,
    categories JSON,
    audits JSON,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_task (task_id),
    INDEX idx_task_no (task_no),
    INDEX idx_score (performance_score)
);
```

### 3.4 lhr_page 表

```sql
CREATE TABLE lhr_page (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    task_no VARCHAR(20) NOT NULL,
    url VARCHAR(500) NOT NULL,
    page_name VARCHAR(200),
    page_path VARCHAR(200),
    status ENUM('pending', 'assigned', 'running', 'completed', 'failed'),
    client_id BIGINT,
    device_type ENUM('desktop', 'mobile'),
    lighthouse_config JSON,
    report_id BIGINT,
    error_message TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    started_at DATETIME,
    completed_at DATETIME,
    INDEX idx_task_no (task_no),
    INDEX idx_status (status)
);
```

## 4. 配置说明

### 4.1 配置文件 (config.py)

```python
class Settings(BaseSettings):
    # 数据库配置
    DB_HOST: str
    DB_PORT: int = 3306
    DB_USER: str
    DB_PASSWORD: str
    DB_NAME: str

    # 任务配置
    TASK_LOCK_TIMEOUT: int = 300    # 任务锁定超时（秒）
    TASK_MAX_RETRIES: int = 3       # 最大重试次数
    HEARTBEAT_INTERVAL: int = 30    # 心跳间隔（秒）

    # 日志配置
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "logs/app.log"

    # 安全配置
    API_KEY: str  # 必填，客户端认证密钥

    class Config:
        env_file = ".env"
```

### 4.2 环境变量

| 变量名 | 必填 | 默认值 | 说明 |
|--------|------|--------|------|
| DB_HOST | 是 | - | MySQL 主机地址 |
| DB_PORT | 否 | 3306 | MySQL 端口 |
| DB_USER | 是 | - | 数据库用户名 |
| DB_PASSWORD | 是 | - | 数据库密码 |
| DB_NAME | 是 | - | 数据库名 |
| API_KEY | 是 | - | API 认证密钥 |
| LOG_LEVEL | 否 | INFO | 日志级别 |
| TASK_LOCK_TIMEOUT | 否 | 300 | 超时时间（秒） |
| TASK_MAX_RETRIES | 否 | 3 | 最大重试次数 |

## 5. 部署指南

### 5.1 传统部署

```bash
cd server

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
export DB_HOST=localhost
export DB_USER=root
export DB_PASSWORD=secret
export DB_NAME=lighthouse
export API_KEY=your-secret-key

# 启动服务
python run.py
```

### 5.2 Docker 部署

```bash
cd server

# 构建镜像
docker build -t lighthouse-collector-api .

# 运行容器
docker run -d -p 8000:8000 \
  -e DB_HOST=mysql.example.com \
  -e DB_USER=root \
  -e DB_PASSWORD=secret \
  -e DB_NAME=lighthouse \
  -e API_KEY=your-secret-key \
  lighthouse-collector-api
```

### 5.3 启动参数

| 参数 | 环境变量 | 默认值 | 说明 |
|------|----------|--------|------|
| 监听地址 | HOST | 0.0.0.0 | 绑定地址 |
| 监听端口 | PORT | 8000 | 绑定端口 |
| 热重载 | RELOAD | false | 开发模式 |
| 工作进程 | WORKERS | 1 | Worker 数量 |
| 日志级别 | LOG_LEVEL | info | 日志详细程度 |

## 6. API 认证

所有 API 端点（除 `/health` 和 `/` 外）都需要通过 `X-API-Key` 头进行认证：

```bash
curl -H "X-API-Key: your-secret-key" \
     http://localhost:8000/api/tasks/
```

## 7. 性能优化建议

1. **数据库连接池**：SQLAlchemy 默认已配置
2. **索引优化**：为高频查询字段添加索引
3. **异步任务**：考虑使用 Celery 处理 Lighthouse 报告上传
4. **缓存**：对统计接口添加 Redis 缓存
5. **读写分离**：主从复制分散查询压力
