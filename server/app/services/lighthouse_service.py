from sqlalchemy.orm import Session
from datetime import datetime
from typing import Dict, Any, Optional, List

from app.models.task import Task, TaskStatus
from app.models.lighthouse_report import LhrRawReport, LhrCwvMetrics, LhrCategoryScore, LhrAuditResult, LhrOpportunity
from app.utils.lhr_parser import LHRParser


class LighthouseService:

    @staticmethod
    def parse_and_save(
        db: Session,
        task_id: str,
        client_id: str,
        raw_report: Dict[str, Any],
        page_id: Optional[int] = None,
    ) -> Optional[LhrRawReport]:
        task = db.query(Task).filter(Task.id == int(task_id)).first()
        if not task:
            return None

        cwv_data = LHRParser.parse_cwv_metrics(raw_report)
        categories_data = LHRParser.parse_categories(raw_report)
        audits_data = LHRParser.parse_audits(raw_report)
        opportunities_data = LHRParser.parse_opportunities(raw_report)

        raw_report_obj = LhrRawReport(
            task_id=task.id,
            task_no=task.task_no,
            client_id=client_id,
            page_id=page_id,
            raw_report=raw_report,
        )
        db.add(raw_report_obj)
        db.flush()

        cwv_metrics = LhrCwvMetrics(
            report_id=raw_report_obj.id,
            task_id=task.id,
            task_no=task.task_no,
            client_id=client_id,
            page_id=page_id,
            performance_score=cwv_data.get("performance_score"),
            fcp=cwv_data.get("fcp"),
            lcp=cwv_data.get("lcp"),
            cls=cwv_data.get("cls"),
            ttfb=cwv_data.get("ttfb"),
            tbt=cwv_data.get("tbt"),
            si=cwv_data.get("si"),
            tti=cwv_data.get("tti"),
            inp=cwv_data.get("inp"),
        )
        db.add(cwv_metrics)

        for cat_data in categories_data:
            category_score = LhrCategoryScore(
                report_id=raw_report_obj.id,
                category=cat_data.get("category"),
                score=cat_data.get("score"),
                score_int=cat_data.get("score_int"),
            )
            db.add(category_score)

        for audit_data in audits_data:
            audit_result = LhrAuditResult(
                report_id=raw_report_obj.id,
                category=audit_data.get("category"),
                audit_id=audit_data.get("audit_id"),
                title=audit_data.get("title"),
                score=audit_data.get("score"),
                numeric_value=audit_data.get("numeric_value"),
                numeric_unit=audit_data.get("numeric_unit"),
                audit_type=audit_data.get("audit_type"),
            )
            db.add(audit_result)

        for opp_data in opportunities_data:
            opportunity = LhrOpportunity(
                report_id=raw_report_obj.id,
                audit_id=opp_data.get("audit_id"),
                title=opp_data.get("title"),
                savings_ms=opp_data.get("savings_ms"),
                savings_bytes=opp_data.get("savings_bytes"),
            )
            db.add(opportunity)

        task.status = TaskStatus.COMPLETED
        task.completed_at = datetime.utcnow()

        db.commit()
        db.refresh(raw_report_obj)
        return raw_report_obj

    @staticmethod
    def get_raw_report_by_task(db: Session, task_id: str) -> Optional[LhrRawReport]:
        return db.query(LhrRawReport).filter(
            LhrRawReport.task_id == int(task_id)
        ).first()

    @staticmethod
    def get_cwv_metrics_by_task(db: Session, task_id: str) -> Optional[LhrCwvMetrics]:
        return db.query(LhrCwvMetrics).filter(
            LhrCwvMetrics.task_id == int(task_id)
        ).first()

    @staticmethod
    def get_recent_cwv_metrics(db: Session, limit: int = 100) -> List[LhrCwvMetrics]:
        return db.query(LhrCwvMetrics).order_by(
            LhrCwvMetrics.created_at.desc()
        ).limit(limit).all()
