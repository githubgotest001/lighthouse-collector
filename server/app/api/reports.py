from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from sqlalchemy import update
from typing import Optional
import logging
from datetime import datetime

from app.api.deps import get_db_session
from app.models.task import Task, Page, TaskStatus
from app.models.lighthouse_report import LhrRawReport, LhrCwvMetrics, LhrCategoryScore, LhrAuditResult, LhrOpportunity
from app.schemas.lighthouse import ReportUpload, ReportUploadResponse
from app.utils.lhr_parser import LHRParser
from app.services.task_group_service import TaskGroupService

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post(
    "/upload",
    response_model=ReportUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="上报Lighthouse报告",
    description="Collector 上报 Lighthouse 采集结果。支持 Gzip 压缩传输（Content-Encoding: gzip），Server 自动解压并将 LHR JSON 拆分写入 5 张表：原始报告、CWV 指标、分类评分、审计明细、优化建议。同时更新关联页面的状态为 completed。",
)
async def upload_report(request: Request, db: Session = Depends(get_db_session)):
    try:
        json_data = getattr(request, "_json", None)
        if json_data is None:
            body = await request.body()
            import gzip
            import json
            if request.headers.get("Content-Encoding") == "gzip":
                decompressed = gzip.decompress(body)
                json_data = json.loads(decompressed)
            else:
                json_data = json.loads(body)

        report_data = ReportUpload(**json_data)

        task = db.query(Task).filter(Task.id == report_data.task_id).first()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")

        raw_report = report_data.report

        raw = LhrRawReport(
            task_id=report_data.task_id,
            task_no=task.task_no,
            client_id=report_data.client_id,
            page_id=report_data.page_id,
            raw_report=raw_report,
        )
        db.add(raw)
        db.flush()

        cwv_data = LHRParser.parse_cwv_metrics(raw_report)
        categories_data = LHRParser.parse_categories(raw_report)
        audits_data = LHRParser.parse_audits(raw_report)
        opportunities_data = LHRParser.parse_opportunities(raw_report)
        cwv = LhrCwvMetrics(
            report_id=raw.id,
            task_id=report_data.task_id,
            task_no=task.task_no,
            client_id=report_data.client_id,
            page_id=report_data.page_id,
            **cwv_data,
        )
        db.add(cwv)

        if categories_data:
            db.bulk_insert_mappings(
                LhrCategoryScore,
                [{"report_id": raw.id, **cat_data} for cat_data in categories_data],
            )
        if audits_data:
            db.bulk_insert_mappings(
                LhrAuditResult,
                [{"report_id": raw.id, **audit_data} for audit_data in audits_data],
            )
        if opportunities_data:
            db.bulk_insert_mappings(
                LhrOpportunity,
                [{"report_id": raw.id, **opp_data} for opp_data in opportunities_data],
            )

        now = datetime.utcnow()
        if report_data.page_id is not None:
            db.execute(
                update(Page)
                .where(Page.id == report_data.page_id)
                .values(
                    status=TaskStatus.COMPLETED,
                    report_id=raw.id,
                    completed_at=now,
                )
            )
        else:
            db.execute(
                update(Page)
                .where(Page.task_no == task.task_no)
                .values(
                    status=TaskStatus.COMPLETED,
                    report_id=raw.id,
                    completed_at=now,
                )
            )

        db.commit()

        # 刷新采集组状态（若该任务属于某个组）
        TaskGroupService.refresh_group_status_by_task(db, task)

        logger.info(
            "Report uploaded for task %s, report_id=%s, categories=%s, audits=%s, opportunities=%s",
            task.task_no,
            raw.id,
            len(categories_data),
            len(audits_data),
            len(opportunities_data),
        )
        return ReportUploadResponse(report_id=raw.id, task_no=task.task_no, status="success")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading report: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
