from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from typing import Optional
import logging
from datetime import datetime

from app.api.deps import get_db_session
from app.models.task import Task, Page, TaskStatus
from app.schemas.lighthouse import ReportUpload

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_report(request: Request, db: Session = Depends(get_db_session)):
    """接收 Lighthouse 报告"""
    try:
        # 优先从 middleware 预解压的数据读取，否则自己解压缩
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

        # 查找任务
        task = db.query(Task).filter(Task.id == report_data.task_id).first()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")

        raw_report = report_data.report
        categories = raw_report.get("categories", {})
        audits = raw_report.get("audits", {})

        performance_score = None
        if "performance" in categories:
            performance_score = int(categories["performance"].get("score", 0) * 100)

        def get_metric(audit_id: str, field: str = "numericValue"):
            audit = audits.get(audit_id, {})
            val = audit.get(field)
            if val is not None:
                return round(val, 2)
            return None

        from app.models.lighthouse_report import LighthouseReport
        db_report = LighthouseReport(
            task_id=report_data.task_id,
            task_no=task.task_no,
            client_id=report_data.client_id,
            raw_report=raw_report,
            performance_score=performance_score,
            fcp=get_metric("first-contentful-paint"),
            lcp=get_metric("largest-contentful-paint"),
            cls=get_metric("cumulative-layout-shift"),
            ttfb=get_metric("server-response-time"),
            fid=get_metric("max-potential-fid"),
            tbt=get_metric("total-blocking-time"),
            si=get_metric("speed-index"),
            fci=get_metric("first-cpu-idle"),
            tti=get_metric("interactive"),
            categories=categories,
            audits=audits,
        )
        db.add(db_report)

        # 同步更新关联 page 的状态（优先精确更新单个 page）
        if report_data.page_id is not None:
            page = db.query(Page).filter(Page.id == report_data.page_id).first()
            if page:
                page.status = TaskStatus.COMPLETED
                page.report_id = db_report.id
                page.completed_at = datetime.utcnow()
                logger.info(f"Report uploaded, page {report_data.page_id} marked completed")
        else:
            pages = db.query(Page).filter(Page.task_no == task.task_no).all()
            for page in pages:
                page.status = TaskStatus.COMPLETED
                page.report_id = db_report.id
                page.completed_at = datetime.utcnow()

        # 任务状态已由 collector 端更新（running→completed），此处仅作保险
        if task.status != TaskStatus.COMPLETED:
            task.status = TaskStatus.COMPLETED
            task.completed_at = datetime.utcnow()

        db.commit()

        logger.info(f"Report uploaded for task {task.task_no}")
        return {"status": "success", "task_id": task.id, "task_no": task.task_no}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading report: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
