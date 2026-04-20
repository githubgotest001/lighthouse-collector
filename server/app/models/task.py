from sqlalchemy import Column, BigInteger, String, DateTime, Enum as SQLEnum, Integer, Text, JSON
from datetime import datetime
import enum

from app.database import Base


class TaskStatus(str, enum.Enum):
    """任务状态枚举"""
    PENDING = "pending"      # 待处理
    ASSIGNED = "assigned"    # 已分配
    RUNNING = "running"      # 执行中
    COMPLETED = "completed"   # 已完成
    FAILED = "failed"        # 失败


class DeviceType(str, enum.Enum):
    """设备类型枚举"""
    DESKTOP = "desktop"      # 桌面端
    MOBILE = "mobile"        # 移动端


class Task(Base):
    """采集任务模型 - 主表"""
    __tablename__ = "lhr_task"

    id = Column(BigInteger, primary_key=True, autoincrement=True)  # 自增主键
    task_no = Column(String(20), unique=True, nullable=False, index=True)  # 任务编号: yyyymmddnnn

    # 采集参数
    device_type = Column(SQLEnum(DeviceType), default=DeviceType.DESKTOP)  # 设备类型: desktop/mobile
    throttling_profile = Column(String(20), default="SimulatedSlow4G")  # 节流配置: SimulatedSlow4G/Fast4G
    screen_emulation = Column(JSON, nullable=True)  # 屏幕模拟配置: {width, height, deviceScaleFactor}

    # 基本信息
    url = Column(String(500), nullable=False, index=True)  # 采集目标 URL
    priority = Column(Integer, default=0)  # 优先级 (0-100)

    # 状态
    status = Column(SQLEnum(TaskStatus), default=TaskStatus.PENDING, index=True)  # 任务状态
    client_id = Column(BigInteger, nullable=True, index=True)  # 执行客户端 ID (无外键)
    retry_count = Column(Integer, default=0)  # 当前重试次数
    max_retries = Column(Integer, default=3)  # 最大重试次数
    error_message = Column(Text, nullable=True)  # 错误信息

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, index=True)  # 创建时间
    locked_at = Column(DateTime, nullable=True)  # 锁定时间
    started_at = Column(DateTime, nullable=True)  # 开始执行时间
    completed_at = Column(DateTime, nullable=True)  # 完成时间

    def __repr__(self):
        return f"<Task(task_no={self.task_no}, url={self.url}, status={self.status})>"

    @property
    def is_locked(self) -> bool:
        """检查任务是否被锁定"""
        return self.status in (TaskStatus.ASSIGNED, TaskStatus.RUNNING)


class Page(Base):
    """采集页面模型 - 子表"""
    __tablename__ = "lhr_page"

    id = Column(BigInteger, primary_key=True, autoincrement=True)  # 自增主键
    task_no = Column(String(20), nullable=False, index=True)  # 关联任务编号

    # 页面信息
    url = Column(String(500), nullable=False, index=True)  # 页面 URL
    page_name = Column(String(200), nullable=True)  # 页面名称
    page_path = Column(String(200), nullable=True)  # 页面路径

    # 采集状态
    status = Column(SQLEnum(TaskStatus), default=TaskStatus.PENDING, index=True)  # 采集状态
    client_id = Column(BigInteger, nullable=True, index=True)  # 执行客户端 ID

    # Lighthouse 配置
    device_type = Column(SQLEnum(DeviceType), nullable=True)  # 设备类型 (继承自任务或单独设置)
    lighthouse_config = Column(JSON, nullable=True)  # 自定义 Lighthouse 配置

    # 结果
    report_id = Column(BigInteger, nullable=True, index=True)  # 关联报告 ID
    error_message = Column(Text, nullable=True)  # 错误信息

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow)  # 创建时间
    started_at = Column(DateTime, nullable=True)  # 开始采集时间
    completed_at = Column(DateTime, nullable=True)  # 完成时间

    def __repr__(self):
        return f"<Page(task_no={self.task_no}, url={self.url}, status={self.status})>"
