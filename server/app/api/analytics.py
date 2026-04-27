from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
from typing import Optional, List

from app.api.deps import get_db_session
from app.models.lighthouse_report import LhrCwvMetrics, LhrCategoryScore, LhrAuditResult, LhrRawReport

router = APIRouter()


@router.get("/summary")
def get_summary(
    days: int = Query(default=7, ge=1, le=90),
    category: Optional[str] = Query(default=None, description="分类筛选: performance / accessibility / best-practices / seo"),
    db: Session = Depends(get_db_session)
):
    since = datetime.utcnow() - timedelta(days=days)

    cwv_query = db.query(LhrCwvMetrics).filter(LhrCwvMetrics.created_at >= since)
    metrics = cwv_query.all()

    if not metrics:
        return {
            "period": f"last {days} days",
            "total_reports": 0,
            "message": "No data available",
        }

    scores = [m.performance_score for m in metrics if m.performance_score is not None]
    fcp_values = [m.fcp for m in metrics if m.fcp is not None]
    lcp_values = [m.lcp for m in metrics if m.lcp is not None]
    cls_values = [m.cls for m in metrics if m.cls is not None]
    ttfb_values = [m.ttfb for m in metrics if m.ttfb is not None]
    tbt_values = [m.tbt for m in metrics if m.tbt is not None]
    inp_values = [m.inp for m in metrics if m.inp is not None]

    def percentile(data: list, p: float) -> Optional[float]:
        if not data:
            return None
        sorted_data = sorted(data)
        idx = int(len(sorted_data) * p / 100)
        return round(sorted_data[min(idx, len(sorted_data) - 1)], 2)

    result = {
        "period": f"last {days} days",
        "total_reports": len(metrics),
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
        "tbt": {
            "avg": round(sum(tbt_values) / len(tbt_values), 0) if tbt_values else None,
            "p75": percentile(tbt_values, 75),
            "p95": percentile(tbt_values, 95),
        },
        "inp": {
            "avg": round(sum(inp_values) / len(inp_values), 0) if inp_values else None,
            "p75": percentile(inp_values, 75),
            "p95": percentile(inp_values, 95),
        },
    }

    if category:
        report_ids_subquery = db.query(LhrRawReport.id).filter(
            LhrRawReport.created_at >= since
        ).subquery()
        cat_scores = db.query(LhrCategoryScore).filter(
            LhrCategoryScore.category == category,
            LhrCategoryScore.report_id.in_(report_ids_subquery)
        ).all()
        cat_values = [c.score_int for c in cat_scores if c.score_int is not None]
        result["category_score"] = {
            "category": category,
            "avg": round(sum(cat_values) / len(cat_values), 1) if cat_values else None,
            "p50": percentile(cat_values, 50),
            "p75": percentile(cat_values, 75),
            "p95": percentile(cat_values, 95),
        }

    return result


@router.get("/trend")
def get_trend(
    days: int = Query(default=7, ge=1, le=90),
    category: Optional[str] = Query(default=None, description="分类评分趋势: performance / accessibility / best-practices / seo"),
    db: Session = Depends(get_db_session)
):
    since = datetime.utcnow() - timedelta(days=days)

    if category:
        rows = db.query(LhrCategoryScore, LhrRawReport.created_at).join(
            LhrRawReport, LhrCategoryScore.report_id == LhrRawReport.id
        ).filter(
            LhrCategoryScore.category == category,
            LhrRawReport.created_at >= since
        ).order_by(LhrRawReport.created_at).all()
        trend = [
            {
                "timestamp": raw_created_at.isoformat(),
                "report_id": cat_score.report_id,
                "category": cat_score.category,
                "score_int": cat_score.score_int,
            }
            for cat_score, raw_created_at in rows
        ]
        return {
            "period": f"last {days} days",
            "category": category,
            "data_points": len(trend),
            "trend": trend,
        }

    metrics = db.query(LhrCwvMetrics).filter(
        LhrCwvMetrics.created_at >= since
    ).order_by(LhrCwvMetrics.created_at).all()

    trend = [
        {
            "timestamp": m.created_at.isoformat(),
            "task_no": m.task_no,
            "performance_score": m.performance_score,
            "fcp": m.fcp,
            "lcp": m.lcp,
            "cls": m.cls,
            "ttfb": m.ttfb,
            "tbt": m.tbt,
            "inp": m.inp,
        }
        for m in metrics
    ]

    return {
        "period": f"last {days} days",
        "data_points": len(trend),
        "trend": trend,
    }


@router.get("/audit-pass-rate")
def get_audit_pass_rate(
    audit_id: str = Query(..., description="审计项 ID"),
    days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db_session)
):
    since = datetime.utcnow() - timedelta(days=days)

    report_ids_subquery = db.query(LhrRawReport.id).filter(
        LhrRawReport.created_at >= since
    ).subquery()

    total = db.query(func.count(LhrAuditResult.id)).filter(
        LhrAuditResult.audit_id == audit_id,
        LhrAuditResult.report_id.in_(report_ids_subquery)
    ).scalar()

    passed = db.query(func.count(LhrAuditResult.id)).filter(
        LhrAuditResult.audit_id == audit_id,
        LhrAuditResult.score == 1.0,
        LhrAuditResult.report_id.in_(report_ids_subquery)
    ).scalar()

    return {
        "audit_id": audit_id,
        "period": f"last {days} days",
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / total, 4) if total > 0 else None,
    }
