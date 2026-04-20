from sqlalchemy import Column, BigInteger, String, DateTime, Integer, Float, JSON
from datetime import datetime

from app.database import Base


class LighthouseReport(Base):
    """Lighthouse 报告模型"""
    __tablename__ = "lhr_report"

    id = Column(BigInteger, primary_key=True, autoincrement=True)  # 自增主键
    task_id = Column(BigInteger, nullable=False, index=True)  # 关联任务 ID
    task_no = Column(String(20), nullable=False, index=True)  # 关联任务编号
    client_id = Column(BigInteger, nullable=False, index=True)  # 采集客户端 ID (无外键)

    # 原始数据
    raw_report = Column(JSON, nullable=False)  # 完整 Lighthouse JSON 报告

    # 核心性能指标
    performance_score = Column(Integer, nullable=True)  # 性能评分 (0-100)
    fcp = Column(Float, nullable=True)  # First Contentful Paint (ms)
    lcp = Column(Float, nullable=True)  # Largest Contentful Paint (ms)
    cls = Column(Float, nullable=True)  # Cumulative Layout Shift
    ttfb = Column(Float, nullable=True)  # Time to First Byte (ms)
    fid = Column(Float, nullable=True)  # First Input Delay (ms)
    tbt = Column(Float, nullable=True)  # Total Blocking Time (ms)
    si = Column(Float, nullable=True)  # Speed Index
    fci = Column(Float, nullable=True)  # First CPU Idle (ms)
    tti = Column(Float, nullable=True)  # Time to Interactive (ms)

    # 分类评分
    categories = Column(JSON, nullable=True)  # 各维度评分
    audits = Column(JSON, nullable=True)  # 详细审计结果

    # 元数据
    created_at = Column(DateTime, default=datetime.utcnow, index=True)  # 创建时间

    # 关联 (不再使用 ORM relationship，避免无外键问题)

    def __repr__(self):
        return f"<LighthouseReport(id={self.id}, task_no={self.task_no}, score={self.performance_score})>"
