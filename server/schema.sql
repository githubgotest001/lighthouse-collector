-- Lighthouse Collector 数据库表结构
-- 使用 lhr_ 前缀 (Lighthouse Report)

-- ============================================
-- 客户端表 (lhr_client)
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_client (
    id INTEGER PRIMARY KEY AUTOINCREMENT,           -- 自增主键
    name VARCHAR(100),                              -- 客户端名称 (可选)
    mac_address VARCHAR(17) UNIQUE,                  -- MAC 地址 (唯一标识)
    region VARCHAR(50) DEFAULT 'Singapore',          -- 所属区域
    status VARCHAR(20) DEFAULT 'offline',           -- 在线状态: online/offline
    last_heartbeat DATETIME,                        -- 最后心跳时间
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP    -- 注册时间
);

CREATE INDEX IF NOT EXISTS idx_client_mac ON lhr_client(mac_address);
CREATE INDEX IF NOT EXISTS idx_client_status ON lhr_client(status);

-- ============================================
-- 采集任务表 (lhr_task)
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_task (
    id INTEGER PRIMARY KEY AUTOINCREMENT,           -- 自增主键
    task_no VARCHAR(20) NOT NULL UNIQUE,          -- 任务编号: yyyymmddnnn
    device_type VARCHAR(20) DEFAULT 'desktop',      -- 设备类型: desktop/mobile
    throttling_profile VARCHAR(20) DEFAULT 'SimulatedSlow4G',  -- 节流配置
    screen_emulation JSON,                          -- 屏幕模拟配置: {width, height, deviceScaleFactor}
    url VARCHAR(500) NOT NULL,                      -- 采集目标 URL
    priority INTEGER DEFAULT 0,                     -- 优先级 (0-100)
    status VARCHAR(20) DEFAULT 'pending',           -- 任务状态: pending/assigned/running/completed/failed
    client_id INTEGER,                              -- 执行客户端 ID (关联 lhr_client.id，无外键)
    retry_count INTEGER DEFAULT 0,                  -- 当前重试次数
    max_retries INTEGER DEFAULT 3,                  -- 最大重试次数
    error_message TEXT,                            -- 错误信息
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
    locked_at DATETIME,                            -- 锁定时间
    started_at DATETIME,                           -- 开始执行时间
    completed_at DATETIME                           -- 完成时间
);

CREATE INDEX IF NOT EXISTS idx_task_no ON lhr_task(task_no);
CREATE INDEX IF NOT EXISTS idx_task_status ON lhr_task(status);
CREATE INDEX IF NOT EXISTS idx_task_client ON lhr_task(client_id);
CREATE INDEX IF NOT EXISTS idx_task_priority ON lhr_task(priority DESC);
CREATE INDEX IF NOT EXISTS idx_task_created ON lhr_task(created_at);

-- ============================================
-- 采集页面表 (lhr_page)
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_page (
    id INTEGER PRIMARY KEY AUTOINCREMENT,           -- 自增主键
    task_no VARCHAR(20) NOT NULL,                  -- 关联任务编号
    url VARCHAR(500) NOT NULL,                      -- 页面 URL
    page_name VARCHAR(200),                         -- 页面名称
    page_path VARCHAR(200),                         -- 页面路径
    status VARCHAR(20) DEFAULT 'pending',           -- 采集状态
    client_id INTEGER,                              -- 执行客户端 ID
    device_type VARCHAR(20),                        -- 设备类型 (继承自任务或单独设置)
    lighthouse_config JSON,                        -- 自定义 Lighthouse 配置
    report_id INTEGER,                              -- 关联报告 ID
    error_message TEXT,                            -- 错误信息
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
    started_at DATETIME,                           -- 开始采集时间
    completed_at DATETIME                           -- 完成时间
);

CREATE INDEX IF NOT EXISTS idx_page_task ON lhr_page(task_no);
CREATE INDEX IF NOT EXISTS idx_page_status ON lhr_page(status);
CREATE INDEX IF NOT EXISTS idx_page_client ON lhr_page(client_id);
CREATE INDEX IF NOT EXISTS idx_page_report ON lhr_page(report_id);

-- ============================================
-- Lighthouse 报告表 (lhr_report)
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_report (
    id INTEGER PRIMARY KEY AUTOINCREMENT,           -- 自增主键
    task_id INTEGER NOT NULL,                      -- 关联任务 ID
    task_no VARCHAR(20) NOT NULL,                  -- 关联任务编号
    client_id INTEGER NOT NULL,                     -- 采集客户端 ID
    raw_report JSON NOT NULL,                      -- 完整 Lighthouse JSON 报告
    performance_score INTEGER,                       -- 性能评分 (0-100)
    fcp REAL,                                      -- First Contentful Paint (ms)
    lcp REAL,                                      -- Largest Contentful Paint (ms)
    cls REAL,                                      -- Cumulative Layout Shift
    ttfb REAL,                                     -- Time to First Byte (ms)
    fid REAL,                                      -- First Input Delay (ms)
    tbt REAL,                                      -- Total Blocking Time (ms)
    si REAL,                                       -- Speed Index
    fci REAL,                                      -- First CPU Idle (ms)
    tti REAL,                                      -- Time to Interactive (ms)
    categories JSON,                               -- 各维度评分
    audits JSON,                                   -- 详细审计结果
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP   -- 创建时间
);

CREATE INDEX IF NOT EXISTS idx_report_task ON lhr_report(task_id);
CREATE INDEX IF NOT EXISTS idx_report_task_no ON lhr_report(task_no);
CREATE INDEX IF NOT EXISTS idx_report_client ON lhr_report(client_id);
CREATE INDEX IF NOT EXISTS idx_report_score ON lhr_report(performance_score);
CREATE INDEX IF NOT EXISTS idx_report_created ON lhr_report(created_at);
