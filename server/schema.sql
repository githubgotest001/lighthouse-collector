-- Lighthouse Collector 数据库表结构
-- 使用 lhr_ 前缀 (Lighthouse Report)
-- 所有表均无外键约束，通过应用层保证数据一致性

-- ============================================
-- 客户端表
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_client (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    name VARCHAR(100) COMMENT '客户端名称',
    mac_address VARCHAR(17) UNIQUE COMMENT 'MAC 地址 (唯一标识)',
    region VARCHAR(50) DEFAULT 'Singapore' COMMENT '所属区域',
    status VARCHAR(20) DEFAULT 'offline' COMMENT '在线状态: online/offline',
    last_heartbeat DATETIME COMMENT '最后心跳时间',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '注册时间',
    INDEX idx_client_mac (mac_address),
    INDEX idx_client_status (status)
) COMMENT = '采集客户端/节点注册信息';

-- ============================================
-- 采集组主表
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_task_group (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    group_no VARCHAR(24) NOT NULL UNIQUE COMMENT '组编号: Gyyyymmddnnn',
    group_name VARCHAR(200) COMMENT '采集组名称',
    repeat_count INTEGER NOT NULL DEFAULT 1 COMMENT '重复采集次数',
    status VARCHAR(20) DEFAULT 'pending' COMMENT '采集组状态: pending/running/completed/failed',
    priority INTEGER DEFAULT 0 COMMENT '优先级 (0-100)',
    device_type VARCHAR(20) DEFAULT 'desktop' COMMENT '设备类型: desktop/mobile',
    throttling_profile VARCHAR(20) DEFAULT 'SimulatedSlow4G' COMMENT '节流配置',
    screen_emulation JSON COMMENT '屏幕模拟配置',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    completed_at DATETIME COMMENT '完成时间',
    INDEX idx_group_no (group_no),
    INDEX idx_group_status (status),
    INDEX idx_group_created (created_at)
) COMMENT = '采集组主表，管理一次创建多次重复采集任务的编排信息';

-- ============================================
-- 采集任务表
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_task (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    task_no VARCHAR(20) NOT NULL UNIQUE COMMENT '任务编号: yyyymmddnnn',
    task_name VARCHAR(200) COMMENT '任务名称',
    group_no VARCHAR(24) COMMENT '所属采集组编号 (关联 lhr_task_group.group_no，无外键)',
    device_type VARCHAR(20) DEFAULT 'desktop' COMMENT '设备类型: desktop/mobile',
    throttling_profile VARCHAR(20) DEFAULT 'SimulatedSlow4G' COMMENT '节流配置',
    screen_emulation JSON COMMENT '屏幕模拟配置: {width, height, deviceScaleFactor}',
    priority INTEGER DEFAULT 0 COMMENT '优先级 (0-100)',
    status VARCHAR(20) DEFAULT 'pending' COMMENT '任务状态: pending/assigned/running/completed/failed',
    client_id BIGINT COMMENT '执行客户端 ID (关联 lhr_client.id，无外键)',
    retry_count INTEGER DEFAULT 0 COMMENT '当前重试次数',
    max_retries INTEGER DEFAULT 3 COMMENT '最大重试次数',
    error_message TEXT COMMENT '错误信息',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    locked_at DATETIME COMMENT '锁定时间',
    started_at DATETIME COMMENT '开始执行时间',
    completed_at DATETIME COMMENT '完成时间',
    INDEX idx_task_status (status),
    INDEX idx_task_client (client_id),
    INDEX idx_task_created (created_at),
    INDEX idx_task_name (task_name),
    INDEX idx_task_group (group_no)
) COMMENT = '采集任务主表，URL 信息由 lhr_page 维护';

-- ============================================
-- 采集组-任务映射表
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_task_group_item (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    group_no VARCHAR(24) NOT NULL COMMENT '采集组编号',
    task_id BIGINT NOT NULL COMMENT '任务 ID',
    task_no VARCHAR(20) NOT NULL COMMENT '任务编号',
    run_seq INTEGER NOT NULL COMMENT '第几次采集，从 1 开始',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    CONSTRAINT uq_group_task UNIQUE (group_no, task_id),
    CONSTRAINT uq_group_run_seq UNIQUE (group_no, run_seq),
    INDEX idx_group_item_group (group_no),
    INDEX idx_group_item_task (task_id),
    INDEX idx_group_item_task_no (task_no),
    INDEX idx_group_item_created (created_at)
) COMMENT = '采集组与任务映射表，一次组任务可包含多个子任务';

-- ============================================
-- 采集页面表
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_page (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    task_no VARCHAR(20) NOT NULL COMMENT '关联任务编号',
    url VARCHAR(500) NOT NULL COMMENT '页面 URL',
    page_name VARCHAR(200) COMMENT '页面名称',
    page_path VARCHAR(200) COMMENT '页面路径',
    status VARCHAR(20) DEFAULT 'pending' COMMENT '采集状态',
    client_id BIGINT COMMENT '执行客户端 ID',
    device_type VARCHAR(20) COMMENT '设备类型 (继承自任务或单独设置)',
    lighthouse_config JSON COMMENT '自定义 Lighthouse 配置',
    report_id BIGINT COMMENT '关联原始报告 ID (关联 lhr_raw_report.id，无外键)',
    error_message TEXT COMMENT '错误信息',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    started_at DATETIME COMMENT '开始采集时间',
    completed_at DATETIME COMMENT '完成时间',
    INDEX idx_page_task (task_no),
    INDEX idx_page_status (status),
    INDEX idx_page_client (client_id),
    INDEX idx_page_report (report_id),
    INDEX idx_page_url (url)
) COMMENT = '采集页面子表，一个 Task 可包含多个 Page，URL 统一由此表维护';

-- ============================================
-- 原始报告归档表
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_raw_report (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    task_id BIGINT NOT NULL COMMENT '关联任务 ID',
    task_no VARCHAR(20) NOT NULL COMMENT '关联任务编号',
    task_name VARCHAR(200) NOT NULL COMMENT '任务名称',
    client_id BIGINT NOT NULL COMMENT '采集客户端 ID',
    page_id BIGINT COMMENT '关联页面 ID',
    raw_report JSON NOT NULL COMMENT '完整 Lighthouse JSON 报告',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    INDEX idx_raw_task (task_id),
    INDEX idx_raw_task_no (task_no),
    INDEX idx_raw_client (client_id),
    INDEX idx_raw_page (page_id),
    INDEX idx_raw_created (created_at)
) COMMENT = 'Lighthouse 原始 JSON 归档表，仅存储完整 LHR，不含指标字段，用于数据回溯';

-- ============================================
-- CWV 核心指标表
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_cwv_metrics (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    report_id BIGINT NOT NULL COMMENT '关联原始报告 ID (与 lhr_raw_report.id 1:1)',
    task_id BIGINT NOT NULL COMMENT '关联任务 ID (冗余，便于独立查询)',
    task_no VARCHAR(20) NOT NULL COMMENT '关联任务编号 (冗余)',
    client_id BIGINT NOT NULL COMMENT '采集客户端 ID (冗余)',
    page_id BIGINT COMMENT '关联页面 ID (冗余)',
    performance_score INTEGER COMMENT '性能评分 (0-100)',
    fcp REAL COMMENT 'First Contentful Paint (ms)',
    lcp REAL COMMENT 'Largest Contentful Paint (ms)',
    cls REAL COMMENT 'Cumulative Layout Shift',
    ttfb REAL COMMENT 'Time to First Byte (ms)',
    tbt REAL COMMENT 'Total Blocking Time (ms)',
    si REAL COMMENT 'Speed Index',
    tti REAL COMMENT 'Time to Interactive (ms)',
    inp REAL COMMENT 'Interaction to Next Paint (ms)',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间 (冗余)',
    CONSTRAINT uq_cwv_report_id UNIQUE (report_id),
    INDEX idx_cwv_task (task_id),
    INDEX idx_cwv_task_no (task_no),
    INDEX idx_cwv_client (client_id),
    INDEX idx_cwv_page (page_id),
    INDEX idx_cwv_score (performance_score),
    INDEX idx_cwv_created (created_at)
) COMMENT = 'CWV 核心指标表，与 lhr_raw_report 通过 report_id 1:1 关联，冗余存储关联字段避免 JOIN 原始表';

-- ============================================
-- 分类评分表
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_category_score (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    report_id BIGINT NOT NULL COMMENT '关联原始报告 ID',
    category VARCHAR(30) NOT NULL COMMENT '分类标识: performance/accessibility/best-practices/seo',
    score REAL COMMENT '评分 (0-1)',
    score_int INTEGER COMMENT '整数评分 (0-100)',
    CONSTRAINT uq_report_category UNIQUE (report_id, category),
    INDEX idx_cat_report (report_id)
) COMMENT = 'Lighthouse 四大分类评分表，每个分类一行，支持评分趋势查询';

-- ============================================
-- 审计项结果表
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_audit_result (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    report_id BIGINT NOT NULL COMMENT '关联原始报告 ID',
    category VARCHAR(30) NOT NULL COMMENT '所属分类',
    audit_id VARCHAR(100) NOT NULL COMMENT '审计项标识 (如 first-contentful-paint)',
    title VARCHAR(200) COMMENT '审计项标题',
    score REAL COMMENT '评分 (0-1, null 表示不适用)',
    numeric_value REAL COMMENT '数值结果',
    numeric_unit VARCHAR(20) COMMENT '数值单位 (ms/element 等)',
    audit_type VARCHAR(20) COMMENT '审计类型: opportunity/diagnostic/informational/metric',
    INDEX idx_audit_report (report_id),
    INDEX idx_audit_report_category (report_id, category),
    INDEX idx_audit_category (category),
    INDEX idx_audit_audit_id (audit_id),
    INDEX idx_audit_type (audit_type)
) COMMENT = 'Lighthouse 审计项结果明细表，每个 audit 一行，支持审计维度细粒度查询';

-- ============================================
-- 优化建议表
-- ============================================
CREATE TABLE IF NOT EXISTS lhr_opportunity (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    report_id BIGINT NOT NULL COMMENT '关联原始报告 ID',
    audit_id VARCHAR(100) NOT NULL COMMENT '审计项标识',
    title VARCHAR(200) COMMENT '建议标题',
    savings_ms REAL DEFAULT 0 COMMENT '预估节省时间 (ms)',
    savings_bytes REAL DEFAULT 0 COMMENT '预估节省字节',
    INDEX idx_opp_report (report_id),
    INDEX idx_opp_savings (savings_ms DESC),
    INDEX idx_opp_audit_id (audit_id)
) COMMENT = 'Lighthouse 优化建议表，存储有节省时间的 opportunity 类审计项，支持优化排序';
