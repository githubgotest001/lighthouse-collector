from sqlalchemy import Column, BigInteger, String, DateTime, Integer, Float, JSON, UniqueConstraint, Index
from datetime import datetime

from app.database import Base


class LhrRawReport(Base):
    __tablename__ = "lhr_raw_report"
    __table_args__ = (
        {'comment': 'Lighthouse 原始 JSON 归档表，仅存储完整 LHR，不含指标字段，用于数据回溯'},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment='自增主键')
    task_id = Column(BigInteger, nullable=False, index=True, comment='关联任务 ID')
    task_no = Column(String(20), nullable=False, index=True, comment='关联任务编号')
    client_id = Column(BigInteger, nullable=False, index=True, comment='采集客户端 ID')
    page_id = Column(BigInteger, nullable=True, index=True, comment='关联页面 ID')
    raw_report = Column(JSON, nullable=False, comment='完整 Lighthouse JSON 报告')
    created_at = Column(DateTime, default=datetime.utcnow, index=True, comment='创建时间')

    def __repr__(self):
        return f"<LhrRawReport(id={self.id}, task_no={self.task_no})>"


class LhrCwvMetrics(Base):
    __tablename__ = "lhr_cwv_metrics"
    __table_args__ = (
        UniqueConstraint("report_id", name="uq_cwv_report_id"),
        {'comment': 'CWV 核心指标表，与 lhr_raw_report 通过 report_id 1:1 关联，冗余存储关联字段避免 JOIN 原始表'},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment='自增主键')
    report_id = Column(BigInteger, nullable=False, unique=True, comment='关联原始报告 ID (与 lhr_raw_report.id 1:1)')
    task_id = Column(BigInteger, nullable=False, index=True, comment='关联任务 ID (冗余，便于独立查询)')
    task_no = Column(String(20), nullable=False, index=True, comment='关联任务编号 (冗余)')
    client_id = Column(BigInteger, nullable=False, index=True, comment='采集客户端 ID (冗余)')
    page_id = Column(BigInteger, nullable=True, index=True, comment='关联页面 ID (冗余)')
    performance_score = Column(Integer, nullable=True, comment='性能评分 (0-100)')
    fcp = Column(Float, nullable=True, comment='First Contentful Paint (ms)')
    lcp = Column(Float, nullable=True, comment='Largest Contentful Paint (ms)')
    cls = Column(Float, nullable=True, comment='Cumulative Layout Shift')
    ttfb = Column(Float, nullable=True, comment='Time to First Byte (ms)')
    tbt = Column(Float, nullable=True, comment='Total Blocking Time (ms)')
    si = Column(Float, nullable=True, comment='Speed Index')
    tti = Column(Float, nullable=True, comment='Time to Interactive (ms)')
    inp = Column(Float, nullable=True, comment='Interaction to Next Paint (ms)')
    created_at = Column(DateTime, default=datetime.utcnow, index=True, comment='创建时间 (冗余)')

    def __repr__(self):
        return f"<LhrCwvMetrics(id={self.id}, report_id={self.report_id}, performance_score={self.performance_score})>"


class LhrCategoryScore(Base):
    __tablename__ = "lhr_category_score"
    __table_args__ = (
        UniqueConstraint("report_id", "category", name="uq_report_category"),
        {'comment': 'Lighthouse 四大分类评分表，每个分类一行，支持评分趋势查询'},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment='自增主键')
    report_id = Column(BigInteger, nullable=False, index=True, comment='关联原始报告 ID')
    category = Column(String(30), nullable=False, comment='分类标识: performance/accessibility/best-practices/seo')
    score = Column(Float, nullable=True, comment='评分 (0-1)')
    score_int = Column(Integer, nullable=True, comment='整数评分 (0-100)')

    def __repr__(self):
        return f"<LhrCategoryScore(id={self.id}, report_id={self.report_id}, category={self.category})>"


class LhrAuditResult(Base):
    __tablename__ = "lhr_audit_result"
    __table_args__ = (
        Index("ix_report_category", "report_id", "category"),
        Index("ix_audit_id", "audit_id"),
        {'comment': 'Lighthouse 审计项结果明细表，每个 audit 一行，支持审计维度细粒度查询'},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment='自增主键')
    report_id = Column(BigInteger, nullable=False, index=True, comment='关联原始报告 ID')
    category = Column(String(30), nullable=False, index=True, comment='所属分类')
    audit_id = Column(String(100), nullable=False, comment='审计项标识 (如 first-contentful-paint)')
    title = Column(String(200), nullable=True, comment='审计项标题')
    score = Column(Float, nullable=True, comment='评分 (0-1, null 表示不适用)')
    numeric_value = Column(Float, nullable=True, comment='数值结果')
    numeric_unit = Column(String(20), nullable=True, comment='数值单位 (ms/element 等)')
    audit_type = Column(String(20), nullable=True, index=True, comment='审计类型: opportunity/diagnostic/informational/metric')

    def __repr__(self):
        return f"<LhrAuditResult(id={self.id}, report_id={self.report_id}, audit_id={self.audit_id})>"


class LhrOpportunity(Base):
    __tablename__ = "lhr_opportunity"

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment='自增主键')
    report_id = Column(BigInteger, nullable=False, index=True, comment='关联原始报告 ID')
    audit_id = Column(String(100), nullable=False, comment='审计项标识')
    title = Column(String(200), nullable=True, comment='建议标题')
    savings_ms = Column(Float, nullable=True, default=0, comment='预估节省时间 (ms)')
    savings_bytes = Column(Float, nullable=True, default=0, comment='预估节省字节')

    __table_args__ = (
        Index("ix_savings_ms", savings_ms.desc()),
        Index("ix_opp_audit_id", "audit_id"),
        {'comment': 'Lighthouse 优化建议表，存储有节省时间的 opportunity 类审计项，支持优化排序'},
    )

    def __repr__(self):
        return f"<LhrOpportunity(id={self.id}, report_id={self.report_id}, audit_id={self.audit_id})>"
