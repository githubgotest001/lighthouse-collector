from sqlalchemy import Column, BigInteger, String, DateTime, Enum as SQLEnum, Integer, Text, JSON, UniqueConstraint
from datetime import datetime
import enum

from app.database import Base


class TaskStatus(str, enum.Enum):
    PENDING = "pending"
    ASSIGNED = "assigned"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class DeviceType(str, enum.Enum):
    DESKTOP = "desktop"
    MOBILE = "mobile"


class TaskGroupStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskGroup(Base):
    __tablename__ = "lhr_task_group"
    __table_args__ = (
        {'comment': '采集组主表，管理一次创建多次重复采集任务的编排信息'},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment='自增主键')
    group_no = Column(String(24), unique=True, nullable=False, index=True, comment='组编号: Gyyyymmddnnn')
    group_name = Column(String(200), nullable=True, comment='采集组名称')
    repeat_count = Column(Integer, nullable=False, default=1, comment='重复采集次数')
    status = Column(SQLEnum(TaskGroupStatus), default=TaskGroupStatus.PENDING, index=True, comment='采集组状态')
    priority = Column(Integer, default=0, comment='优先级 (0-100)')
    device_type = Column(SQLEnum(DeviceType), default=DeviceType.DESKTOP, comment='设备类型: desktop/mobile')
    throttling_profile = Column(String(20), default="SimulatedSlow4G", comment='节流配置')
    screen_emulation = Column(JSON, nullable=True, comment='屏幕模拟配置')
    created_at = Column(DateTime, default=datetime.utcnow, index=True, comment='创建时间')
    completed_at = Column(DateTime, nullable=True, comment='完成时间')

    def __repr__(self):
        return f"<TaskGroup(group_no={self.group_no}, repeat_count={self.repeat_count}, status={self.status})>"


class Task(Base):
    __tablename__ = "lhr_task"
    __table_args__ = (
        {'comment': '采集任务主表，URL 信息由 lhr_page 维护'},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment='自增主键')
    task_no = Column(String(20), unique=True, nullable=False, index=True, comment='任务编号: yyyymmddnnn')
    task_name = Column(String(200), nullable=True, comment='任务名称')
    group_no = Column(String(24), nullable=True, index=True, comment='所属采集组编号 (关联 lhr_task_group.group_no，无外键)')
    device_type = Column(SQLEnum(DeviceType), default=DeviceType.DESKTOP, comment='设备类型: desktop/mobile')
    throttling_profile = Column(String(20), default="SimulatedSlow4G", comment='节流配置')
    screen_emulation = Column(JSON, nullable=True, comment='屏幕模拟配置: {width, height, deviceScaleFactor}')
    priority = Column(Integer, default=0, comment='优先级 (0-100)')
    status = Column(SQLEnum(TaskStatus), default=TaskStatus.PENDING, index=True, comment='任务状态: pending/assigned/running/completed/failed')
    client_id = Column(BigInteger, nullable=True, index=True, comment='执行客户端 ID (关联 lhr_client.id，无外键)')
    retry_count = Column(Integer, default=0, comment='当前重试次数')
    max_retries = Column(Integer, default=3, comment='最大重试次数')
    error_message = Column(Text, nullable=True, comment='错误信息')
    created_at = Column(DateTime, default=datetime.utcnow, index=True, comment='创建时间')
    locked_at = Column(DateTime, nullable=True, comment='锁定时间')
    started_at = Column(DateTime, nullable=True, comment='开始执行时间')
    completed_at = Column(DateTime, nullable=True, comment='完成时间')

    def __repr__(self):
        return f"<Task(task_no={self.task_no}, task_name={self.task_name}, status={self.status})>"

    @property
    def is_locked(self) -> bool:
        return self.status in (TaskStatus.ASSIGNED, TaskStatus.RUNNING)


class Page(Base):
    __tablename__ = "lhr_page"
    __table_args__ = (
        {'comment': '采集页面子表，一个 Task 可包含多个 Page，URL 统一由此表维护'},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment='自增主键')
    task_no = Column(String(20), nullable=False, index=True, comment='关联任务编号')
    url = Column(String(500), nullable=False, index=True, comment='页面 URL')
    page_name = Column(String(200), nullable=True, comment='页面名称')
    page_path = Column(String(200), nullable=True, comment='页面路径')
    status = Column(SQLEnum(TaskStatus), default=TaskStatus.PENDING, index=True, comment='采集状态')
    client_id = Column(BigInteger, nullable=True, index=True, comment='执行客户端 ID')
    device_type = Column(SQLEnum(DeviceType), nullable=True, comment='设备类型 (继承自任务或单独设置)')
    lighthouse_config = Column(JSON, nullable=True, comment='自定义 Lighthouse 配置')
    report_id = Column(BigInteger, nullable=True, index=True, comment='关联原始报告 ID (关联 lhr_raw_report.id，无外键)')
    error_message = Column(Text, nullable=True, comment='错误信息')
    created_at = Column(DateTime, default=datetime.utcnow, comment='创建时间')
    started_at = Column(DateTime, nullable=True, comment='开始采集时间')
    completed_at = Column(DateTime, nullable=True, comment='完成时间')

    def __repr__(self):
        return f"<Page(task_no={self.task_no}, url={self.url}, status={self.status})>"


class TaskGroupItem(Base):
    __tablename__ = "lhr_task_group_item"
    __table_args__ = (
        UniqueConstraint("group_no", "task_id", name="uq_group_task"),
        UniqueConstraint("group_no", "run_seq", name="uq_group_run_seq"),
        {'comment': '采集组与任务映射表，一次组任务可包含多个子任务'},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment='自增主键')
    group_no = Column(String(24), nullable=False, index=True, comment='采集组编号')
    task_id = Column(BigInteger, nullable=False, index=True, comment='任务 ID')
    task_no = Column(String(20), nullable=False, index=True, comment='任务编号')
    run_seq = Column(Integer, nullable=False, comment='第几次采集，从 1 开始')
    created_at = Column(DateTime, default=datetime.utcnow, index=True, comment='创建时间')

    def __repr__(self):
        return f"<TaskGroupItem(group_no={self.group_no}, task_no={self.task_no}, run_seq={self.run_seq})>"
