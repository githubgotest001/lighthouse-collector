from sqlalchemy.orm import Session
from datetime import datetime
from typing import Dict, Any, Optional

from app.models.task import Task, TaskStatus
from app.models.lighthouse_report import LighthouseReport
from app.utils.lhr_parser import LHRParser


class LighthouseService:
    """Lighthouse 报告服务"""

    @staticmethod
    def parse_and_save(
        db: Session,
        task_id: str,
        client_id: str,
        raw_report: Dict[str, Any]
    ) -> Optional[LighthouseReport]:
        """解析 LHR 并保存到数据库"""
        task = db.query(Task).filter(Task.id == int(task_id)).first()
        if not task:
            return None

        parsed = LHRParser.parse(raw_report)

        report = LighthouseReport(
            id=f"{task_id}_report",
            task_id=task_id,
            client_id=client_id,
            raw_report=raw_report,
            performance_score=parsed.get("performance_score"),
            fcp=parsed.get("fcp"),
            lcp=parsed.get("lcp"),
            cls=parsed.get("cls"),
            ttfb=parsed.get("ttfb"),
            fid=parsed.get("fid"),
            tbt=parsed.get("tbt"),
            si=parsed.get("si"),
            fci=parsed.get("fci"),
            tti=parsed.get("tti"),
            categories=parsed.get("categories"),
            audits=parsed.get("audits"),
        )

        db.add(report)

        task.status = TaskStatus.COMPLETED
        task.completed_at = datetime.utcnow()

        db.commit()
        db.refresh(report)
        return report

    @staticmethod
    def get_report_by_task(db: Session, task_id: str) -> Optional[LighthouseReport]:
        """根据任务ID获取报告"""
        return db.query(LighthouseReport).filter(
            LighthouseReport.task_id == task_id
        ).first()

    @staticmethod
    def get_recent_reports(
        db: Session,
        limit: int = 100,
        url_contains: Optional[str] = None
    ):
        """获取最近的报告"""
        query = db.query(LighthouseReport).join(Task)
        if url_contains:
            query = query.filter(Task.url.contains(url_contains))
        return query.order_by(LighthouseReport.created_at.desc()).limit(limit).all()
