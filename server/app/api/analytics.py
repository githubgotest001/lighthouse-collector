from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import select
from datetime import datetime, timedelta
from typing import Optional

from app.api.deps import get_db_session
from app.models.task import Task
from app.models.lighthouse_report import LighthouseReport

router = APIRouter()


@router.get("/summary")
def get_summary(
    url: Optional[str] = None,
    days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db_session)
):
    """获取性能统计摘要"""
    since = datetime.utcnow() - timedelta(days=days)

    query = db.query(LighthouseReport).select_from(LighthouseReport).join(
        Task, LighthouseReport.task_id == Task.id
    ).filter(LighthouseReport.created_at >= since)
    if url:
        query = query.filter(Task.url.contains(url))

    reports = query.all()

    if not reports:
        return {
            "period": f"last {days} days",
            "url_filter": url,
            "total_reports": 0,
            "message": "No data available"
        }

    scores = [r.performance_score for r in reports if r.performance_score is not None]
    fcp_values = [r.fcp for r in reports if r.fcp is not None]
    lcp_values = [r.lcp for r in reports if r.lcp is not None]
    cls_values = [r.cls for r in reports if r.cls is not None]
    ttfb_values = [r.ttfb for r in reports if r.ttfb is not None]

    def percentile(data: list, p: float) -> Optional[float]:
        if not data:
            return None
        sorted_data = sorted(data)
        idx = int(len(sorted_data) * p / 100)
        return round(sorted_data[min(idx, len(sorted_data) - 1)], 2)

    return {
        "period": f"last {days} days",
        "url_filter": url,
        "total_reports": len(reports),
        "performance_score": {
            "avg": round(sum(scores) / len(scores), 1) if scores else None,
            "p50": percentile(scores, 50),
            "p75": percentile(scores, 75),
            "p95": percentile(scores, 95),
            "min": min(scores) if scores else None,
            "max": max(scores) if scores else None,
        },
        "fcp": {
            "avg": round(sum(fcp_values) / len(fcp_values), 0) if fcp_values else None,
            "p75": percentile(fcp_values, 75),
            "p95": percentile(fcp_values, 95),
        },
        "lcp": {
            "avg": round(sum(lcp_values) / len(lcp_values), 0) if lcp_values else None,
            "p75": percentile(lcp_values, 75),
            "p95": percentile(lcp_values, 95),
        },
        "cls": {
            "avg": round(sum(cls_values) / len(cls_values), 4) if cls_values else None,
            "p75": percentile(cls_values, 75),
            "p95": percentile(cls_values, 95),
        },
        "ttfb": {
            "avg": round(sum(ttfb_values) / len(ttfb_values), 0) if ttfb_values else None,
            "p75": percentile(ttfb_values, 75),
            "p95": percentile(ttfb_values, 95),
        },
    }


@router.get("/trend")
def get_trend(
    url: Optional[str] = None,
    days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db_session)
):
    """获取性能趋势数据"""
    since = datetime.utcnow() - timedelta(days=days)

    query = db.query(LighthouseReport).select_from(LighthouseReport).join(
        Task, LighthouseReport.task_id == Task.id
    ).filter(LighthouseReport.created_at >= since)
    if url:
        query = query.filter(Task.url.contains(url))

    reports = query.order_by(LighthouseReport.created_at).all()

    task_nos = list({r.task_no for r in reports})
    task_url_map = {
        t.task_no: t.url
        for t in db.query(Task.task_no, Task.url).filter(Task.task_no.in_(task_nos)).all()
    }

    trend = [
        {
            "timestamp": r.created_at.isoformat(),
            "url": task_url_map.get(r.task_no),
            "performance_score": r.performance_score,
            "fcp": r.fcp,
            "lcp": r.lcp,
            "cls": r.cls,
            "ttfb": r.ttfb,
        }
        for r in reports
    ]

    return {
        "period": f"last {days} days",
        "url_filter": url,
        "data_points": len(trend),
        "trend": trend,
    }
