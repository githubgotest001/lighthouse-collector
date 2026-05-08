from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
from typing import Optional, List
from collections import defaultdict

from app.api.deps import get_db_session
from app.models.lighthouse_report import (
    LhrCwvMetrics, LhrCategoryScore, LhrAuditResult,
    LhrRawReport, LhrOpportunity,
)
from app.models.task import Page, Task, TaskStatus, TaskGroup
from app.models.client import Client

router = APIRouter()

CWV_THRESHOLDS = {
    "lcp": {"good": 2500, "poor": 4000},
    "fcp": {"good": 1800, "poor": 3000},
    "cls": {"good": 0.1, "poor": 0.25},
    "ttfb": {"good": 800, "poor": 1800},
    "tbt": {"good": 200, "poor": 600},
    "inp": {"good": 200, "poor": 500},
}


def percentile(data: list, p: float) -> Optional[float]:
    if not data:
        return None
    sorted_data = sorted(data)
    idx = int(len(sorted_data) * p / 100)
    return round(sorted_data[min(idx, len(sorted_data) - 1)], 2)


def cwv_rating(metric_name: str, value: Optional[float]) -> Optional[str]:
    if value is None:
        return None
    thresholds = CWV_THRESHOLDS.get(metric_name)
    if not thresholds:
        return None
    if value <= thresholds["good"]:
        return "good"
    elif value <= thresholds["poor"]:
        return "needs-improvement"
    return "poor"


def score_rating(value: Optional[float]) -> Optional[str]:
    if value is None:
        return None
    if value >= 90:
        return "good"
    if value >= 50:
        return "needs-improvement"
    return "poor"


def baseline_eval(metric_name: str, value: Optional[float]) -> dict:
    if value is None:
        return {"status": None, "gap": None, "good_threshold": None}
    if metric_name == "performance_score":
        good_threshold = 90
        return {
            "status": score_rating(value),
            "gap": round(value - good_threshold, 2),
            "good_threshold": good_threshold,
        }
    thresholds = CWV_THRESHOLDS.get(metric_name)
    if not thresholds:
        return {"status": None, "gap": None, "good_threshold": None}
    good_threshold = thresholds["good"]
    return {
        "status": cwv_rating(metric_name, value),
        "gap": round(good_threshold - value, 4),
        "good_threshold": good_threshold,
    }


def metrics_to_dict(m: LhrCwvMetrics) -> dict:
    return {
        "performance_score": m.performance_score,
        "fcp": m.fcp,
        "lcp": m.lcp,
        "cls": m.cls,
        "ttfb": m.ttfb,
        "tbt": m.tbt,
        "si": m.si,
        "tti": m.tti,
        "inp": m.inp,
    }


def calc_metric_diff(latest: dict, previous: dict) -> dict:
    diff = {}
    for key in ["performance_score", "fcp", "lcp", "cls", "ttfb", "tbt", "si", "tti", "inp"]:
        l_val = latest.get(key)
        p_val = previous.get(key)
        if l_val is not None and p_val is not None:
            change = round(l_val - p_val, 4)
            change_pct = round((l_val - p_val) / p_val * 100, 2) if p_val != 0 else None
            diff[key] = {
                "latest": l_val,
                "previous": p_val,
                "change": change,
                "change_pct": change_pct,
            }
    return diff


def calc_metric_diff_loose(latest: dict, previous: dict) -> dict:
    """用于环比展示：即便 previous 缺失也返回 latest/previous 字段，便于前端给出'上期无数据'提示。"""
    diff = {}
    for key in ["performance_score", "fcp", "lcp", "cls", "ttfb", "tbt", "si", "tti", "inp"]:
        l_val = latest.get(key)
        p_val = previous.get(key)
        if l_val is None and p_val is None:
            continue
        if l_val is not None and p_val is not None:
            change = round(l_val - p_val, 4)
            change_pct = round((l_val - p_val) / p_val * 100, 2) if p_val != 0 else None
        else:
            change = None
            change_pct = None
        diff[key] = {
            "latest": l_val,
            "previous": p_val,
            "change": change,
            "change_pct": change_pct,
        }
    return diff


@router.get(
    "/summary",
    summary="统计摘要",
    description="获取指定时间范围内的 CWV 核心指标统计摘要，返回平均值、P50、P75、P95 等分位数。支持按分类和 URL 筛选。",
)
def get_summary(
    days: int = Query(default=7, ge=1, le=90),
    category: Optional[str] = Query(default=None, description="分类筛选: performance / accessibility / best-practices / seo"),
    url: Optional[str] = Query(default=None, description="按页面 URL 筛选（精确匹配）"),
    db: Session = Depends(get_db_session),
):
    since = datetime.utcnow() - timedelta(days=days)

    cwv_query = db.query(LhrCwvMetrics).filter(LhrCwvMetrics.created_at >= since)
    if url:
        cwv_query = cwv_query.join(Page, LhrCwvMetrics.page_id == Page.id).filter(Page.url == url)
    metrics = cwv_query.all()

    if not metrics:
        return {
            "period": f"last {days} days",
            "total_reports": 0,
            "url": url,
            "message": "No data available",
        }

    scores = [m.performance_score for m in metrics if m.performance_score is not None]
    fcp_values = [m.fcp for m in metrics if m.fcp is not None]
    lcp_values = [m.lcp for m in metrics if m.lcp is not None]
    cls_values = [m.cls for m in metrics if m.cls is not None]
    ttfb_values = [m.ttfb for m in metrics if m.ttfb is not None]
    tbt_values = [m.tbt for m in metrics if m.tbt is not None]
    inp_values = [m.inp for m in metrics if m.inp is not None]

    result = {
        "period": f"last {days} days",
        "url": url,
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
        report_ids_query = db.query(LhrRawReport.id).filter(LhrRawReport.created_at >= since)
        if url:
            report_ids_query = report_ids_query.join(Page, LhrRawReport.page_id == Page.id).filter(Page.url == url)
        report_ids_subquery = report_ids_query.subquery()

        cat_scores = db.query(LhrCategoryScore).filter(
            LhrCategoryScore.category == category,
            LhrCategoryScore.report_id.in_(report_ids_subquery),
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


@router.get(
    "/trend",
    summary="趋势数据",
    description="获取 CWV 指标或分类评分的时间序列趋势。默认返回 CWV 指标趋势，指定 category 时返回对应分类评分趋势。支持按 URL 筛选。",
)
def get_trend(
    days: int = Query(default=7, ge=1, le=90),
    category: Optional[str] = Query(default=None, description="分类评分趋势: performance / accessibility / best-practices / seo"),
    url: Optional[str] = Query(default=None, description="按页面 URL 筛选（精确匹配）"),
    db: Session = Depends(get_db_session),
):
    since = datetime.utcnow() - timedelta(days=days)

    if category:
        rows = db.query(LhrCategoryScore, LhrRawReport.created_at).join(
            LhrRawReport, LhrCategoryScore.report_id == LhrRawReport.id
        ).filter(
            LhrCategoryScore.category == category,
            LhrRawReport.created_at >= since,
        )
        if url:
            rows = rows.join(Page, LhrRawReport.page_id == Page.id).filter(Page.url == url)
        rows = rows.order_by(LhrRawReport.created_at).all()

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
            "url": url,
            "category": category,
            "data_points": len(trend),
            "trend": trend,
        }

    metrics_query = db.query(LhrCwvMetrics).filter(LhrCwvMetrics.created_at >= since)
    if url:
        metrics_query = metrics_query.join(Page, LhrCwvMetrics.page_id == Page.id).filter(Page.url == url)
    metrics = metrics_query.order_by(LhrCwvMetrics.created_at).all()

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
        "url": url,
        "data_points": len(trend),
        "trend": trend,
    }


@router.get(
    "/audit-pass-rate",
    summary="审计项通过率",
    description="查询指定审计项在给定时间范围内的通过率。通过率 = 评分为 1.0 的报告数 / 总报告数。支持按 URL 筛选。",
)
def get_audit_pass_rate(
    audit_id: str = Query(..., description="审计项 ID"),
    days: int = Query(default=7, ge=1, le=90),
    url: Optional[str] = Query(default=None, description="按页面 URL 筛选（精确匹配）"),
    db: Session = Depends(get_db_session),
):
    since = datetime.utcnow() - timedelta(days=days)

    report_ids_query = db.query(LhrRawReport.id).filter(LhrRawReport.created_at >= since)
    if url:
        report_ids_query = report_ids_query.join(Page, LhrRawReport.page_id == Page.id).filter(Page.url == url)
    report_ids_subquery = report_ids_query.subquery()

    total = db.query(func.count(LhrAuditResult.id)).filter(
        LhrAuditResult.audit_id == audit_id,
        LhrAuditResult.report_id.in_(report_ids_subquery),
    ).scalar()

    passed = db.query(func.count(LhrAuditResult.id)).filter(
        LhrAuditResult.audit_id == audit_id,
        LhrAuditResult.score == 1.0,
        LhrAuditResult.report_id.in_(report_ids_subquery),
    ).scalar()

    return {
        "audit_id": audit_id,
        "period": f"last {days} days",
        "url": url,
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / total, 4) if total > 0 else None,
    }


@router.get(
    "/pages-overview",
    summary="页面列表聚合",
    description="以 URL+设备类型 为分组，聚合 CWV 指标，含最新值、环比趋势和 CWV 评级状态。支持 URL 关键词搜索、设备类型筛选、多种排序字段和分页。",
)
def get_pages_overview(
    url_keyword: Optional[str] = Query(default=None, description="URL 关键词搜索"),
    device_type: Optional[str] = Query(default=None, description="设备类型: desktop / mobile"),
    days: int = Query(default=30, ge=1, le=90),
    sort_by: str = Query(default="performance_score", description="排序字段: performance_score / lcp / cls / fcp / ttfb / tbt / inp"),
    sort_order: str = Query(default="asc", description="排序方向: asc / desc"),
    page: int = Query(default=1, ge=1, description="页码"),
    page_size: int = Query(default=20, ge=1, le=100, description="每页条数"),
    db: Session = Depends(get_db_session),
):
    since = datetime.utcnow() - timedelta(days=days)

    query = (
        db.query(LhrCwvMetrics, Page.url, Page.page_name, Page.device_type)
        .join(Page, LhrCwvMetrics.page_id == Page.id)
        .filter(LhrCwvMetrics.created_at >= since)
    )
    if url_keyword:
        query = query.filter(Page.url.contains(url_keyword))
    if device_type:
        query = query.filter(Page.device_type == device_type)

    rows = query.order_by(LhrCwvMetrics.created_at.desc()).all()

    groups = defaultdict(list)
    page_names = {}
    for m, p_url, p_name, d_type in rows:
        key = (p_url, d_type or "unknown")
        groups[key].append(m)
        if p_name and key not in page_names:
            page_names[key] = p_name

    items = []
    for (p_url, d_type), metrics_list in groups.items():
        latest_m = metrics_list[0]
        previous_m = metrics_list[1] if len(metrics_list) > 1 else None

        latest_metrics = metrics_to_dict(latest_m)
        previous_metrics = metrics_to_dict(previous_m) if previous_m else None

        cwv_status = {}
        for metric_name in ["lcp", "cls", "inp"]:
            rating = cwv_rating(metric_name, latest_metrics.get(metric_name))
            if rating:
                cwv_status[metric_name] = rating

        if previous_metrics:
            score_diff = (latest_metrics.get("performance_score") or 0) - (previous_metrics.get("performance_score") or 0)
            if score_diff > 2:
                score_trend = "improving"
            elif score_diff < -2:
                score_trend = "declining"
            else:
                score_trend = "stable"
        else:
            score_trend = None

        items.append({
            "url": p_url,
            "page_name": page_names.get((p_url, d_type)),
            "device_type": d_type,
            "latest_task_no": latest_m.task_no,
            "latest_report_at": latest_m.created_at.isoformat(),
            "report_count": len(metrics_list),
            "latest_metrics": latest_metrics,
            "previous_metrics": previous_metrics,
            "score_trend": score_trend,
            "cwv_status": cwv_status,
        })

    reverse = sort_order == "desc"

    def get_sort_value(item):
        metrics = item.get("latest_metrics") or {}
        val = metrics.get(sort_by)
        if val is None:
            return float("inf") if not reverse else float("-inf")
        return val

    items.sort(key=get_sort_value, reverse=reverse)

    total = len(items)
    start = (page - 1) * page_size
    end = start + page_size
    paginated_items = items[start:end]

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": paginated_items,
    }


@router.get(
    "/page-comparison",
    summary="单页面历史对比",
    description="对同一 URL 跨任务的采集结果进行历史对比，按时间倒序返回记录，自动计算相邻两次采集的指标差异（diff）。",
)
def get_page_comparison(
    url: str = Query(..., description="页面 URL（精确匹配）"),
    device_type: Optional[str] = Query(default=None, description="设备类型: desktop / mobile"),
    days: int = Query(default=30, ge=1, le=90),
    limit: int = Query(default=20, ge=1, le=100, description="最多返回几条记录"),
    db: Session = Depends(get_db_session),
):
    since = datetime.utcnow() - timedelta(days=days)

    query = (
        db.query(LhrCwvMetrics, Page.url, Page.page_name, Page.device_type)
        .join(Page, LhrCwvMetrics.page_id == Page.id)
        .filter(Page.url == url, LhrCwvMetrics.created_at >= since)
    )
    if device_type:
        query = query.filter(Page.device_type == device_type)

    rows = query.order_by(LhrCwvMetrics.created_at.desc()).limit(limit).all()

    if not rows:
        return {
            "url": url,
            "page_name": None,
            "device_type": device_type,
            "comparison": [],
            "diff": None,
            "message": "No data found for this URL",
        }

    page_name = rows[0][2]
    actual_device_type = rows[0][3]

    report_ids = [m.report_id for m, _, _, _ in rows]

    cat_scores_rows = (
        db.query(LhrCategoryScore)
        .filter(LhrCategoryScore.report_id.in_(report_ids))
        .all()
    )
    cat_by_report = defaultdict(dict)
    for cs in cat_scores_rows:
        cat_by_report[cs.report_id][cs.category] = cs.score_int

    client_ids = list(set(m.client_id for m, _, _, _ in rows))
    client_region_map = {}
    if client_ids:
        clients = db.query(Client).filter(Client.id.in_(client_ids)).all()
        client_region_map = {c.id: c.region for c in clients}

    comparison = []
    for m, _, _, _ in rows:
        entry = metrics_to_dict(m)
        entry.update({
            "task_no": m.task_no,
            "task_created_at": m.created_at.isoformat(),
            "client_id": m.client_id,
            "region": client_region_map.get(m.client_id),
            "report_id": m.report_id,
            "categories": cat_by_report.get(m.report_id, {}),
        })
        comparison.append(entry)

    diff = None
    if len(comparison) >= 2:
        diff = calc_metric_diff(comparison[0], comparison[1])

    return {
        "url": url,
        "page_name": page_name,
        "device_type": actual_device_type,
        "comparison": comparison,
        "diff": diff,
    }


@router.get(
    "/page-detail/{page_id}",
    summary="页面详细报告",
    description="获取页面完整的 Lighthouse 报告数据，包括：CWV 核心指标、四大分类评分、失败审计项（score<1，opportunity 类型优先排序）、优化建议（按节省时间降序）、CWV 评级（按 Google 阈值：good/needs-improvement/poor）。",
)
def get_page_detail(
    page_id: int,
    db: Session = Depends(get_db_session),
):
    page = db.query(Page).filter(Page.id == page_id).first()
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")

    result = {
        "page": {
            "id": page.id,
            "url": page.url,
            "page_name": page.page_name,
            "task_no": page.task_no,
            "device_type": page.device_type,
            "status": page.status,
            "created_at": page.created_at.isoformat() if page.created_at else None,
            "completed_at": page.completed_at.isoformat() if page.completed_at else None,
        },
    }

    if not page.report_id:
        result.update({
            "cwv_metrics": None,
            "category_scores": [],
            "failed_audits": [],
            "opportunities": [],
            "cwv_assessment": {},
        })
        return result

    report_id = page.report_id

    cwv = db.query(LhrCwvMetrics).filter(LhrCwvMetrics.report_id == report_id).first()
    result["cwv_metrics"] = metrics_to_dict(cwv) if cwv else None

    cat_scores = db.query(LhrCategoryScore).filter(LhrCategoryScore.report_id == report_id).all()
    result["category_scores"] = [
        {"category": c.category, "score": c.score, "score_int": c.score_int}
        for c in cat_scores
    ]

    failed_audits = (
        db.query(LhrAuditResult)
        .filter(
            LhrAuditResult.report_id == report_id,
            LhrAuditResult.score.isnot(None),
            LhrAuditResult.score < 1.0,
        )
        .all()
    )
    failed_audits_sorted = sorted(failed_audits, key=lambda a: (
        0 if a.audit_type == "opportunity" else 1,
        -(a.numeric_value or 0),
    ))
    result["failed_audits"] = [
        {
            "audit_id": a.audit_id,
            "title": a.title,
            "category": a.category,
            "score": a.score,
            "numeric_value": a.numeric_value,
            "numeric_unit": a.numeric_unit,
            "audit_type": a.audit_type,
        }
        for a in failed_audits_sorted
    ]

    opportunities = (
        db.query(LhrOpportunity)
        .filter(LhrOpportunity.report_id == report_id)
        .order_by(LhrOpportunity.savings_ms.desc())
        .all()
    )
    result["opportunities"] = [
        {
            "audit_id": o.audit_id,
            "title": o.title,
            "savings_ms": o.savings_ms,
            "savings_bytes": o.savings_bytes,
        }
        for o in opportunities
    ]

    if cwv:
        assessment = {}
        for metric_name, thresholds in CWV_THRESHOLDS.items():
            value = getattr(cwv, metric_name, None)
            assessment[metric_name] = {
                "value": value,
                "rating": cwv_rating(metric_name, value),
                "thresholds": thresholds,
            }
        result["cwv_assessment"] = assessment
    else:
        result["cwv_assessment"] = {}

    return result


@router.get(
    "/task-comparison",
    summary="多任务横向对比",
    description="对比多个任务的公共 URL 集合性能数据，以第一个任务为基准计算各指标差值（delta）。典型场景：对比不同区域节点采集同一批 URL 的性能差异。",
)
def get_task_comparison(
    task_nos: str = Query(..., description="逗号分隔的任务编号列表"),
    url: Optional[str] = Query(default=None, description="只对比某个 URL"),
    category: Optional[str] = Query(default=None, description="只看某个分类"),
    db: Session = Depends(get_db_session),
):
    task_no_list = [t.strip() for t in task_nos.split(",") if t.strip()]

    if not task_no_list:
        return {"tasks": [], "pages": [], "message": "No task_nos provided"}

    tasks = db.query(Task).filter(Task.task_no.in_(task_no_list)).all()
    task_map = {t.task_no: t for t in tasks}

    client_ids = [t.client_id for t in tasks if t.client_id]
    client_region_map = {}
    if client_ids:
        clients = db.query(Client).filter(Client.id.in_(client_ids)).all()
        client_region_map = {c.id: c.region for c in clients}

    tasks_info = []
    for tno in task_no_list:
        t = task_map.get(tno)
        if t:
            tasks_info.append({
                "task_no": t.task_no,
                "task_name": t.task_name,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "region": client_region_map.get(t.client_id) if t.client_id else None,
                "device_type": t.device_type,
            })

    page_query = db.query(Page).filter(Page.task_no.in_(task_no_list))
    if url:
        page_query = page_query.filter(Page.url == url)
    all_pages = page_query.all()

    page_ids = [p.id for p in all_pages if p.report_id is not None]

    if not page_ids:
        return {"tasks": tasks_info, "pages": [], "message": "No completed pages found"}

    cwv_metrics = db.query(LhrCwvMetrics).filter(LhrCwvMetrics.page_id.in_(page_ids)).all()
    metrics_by_page = {m.page_id: m for m in cwv_metrics}

    url_pages = defaultdict(dict)
    url_page_names = {}
    for p in all_pages:
        if p.report_id is not None:
            url_pages[p.url][p.task_no] = p
            if p.url not in url_page_names and p.page_name:
                url_page_names[p.url] = p.page_name

    cat_by_report = {}
    if category:
        report_ids = [p.report_id for p in all_pages if p.report_id]
        if report_ids:
            cat_rows = db.query(LhrCategoryScore).filter(
                LhrCategoryScore.report_id.in_(report_ids),
                LhrCategoryScore.category == category,
            ).all()
            for c in cat_rows:
                cat_by_report.setdefault(c.report_id, {})[c.category] = c.score_int

    pages_result = []
    for page_url, task_pages in url_pages.items():
        metrics_by_task = {}
        for tno, p in task_pages.items():
            m = metrics_by_page.get(p.id)
            if m:
                entry = metrics_to_dict(m)
                if category and p.report_id in cat_by_report:
                    entry["category_score"] = cat_by_report[p.report_id].get(category)
                metrics_by_task[tno] = entry

        delta = {}
        first_task_no = task_no_list[0]
        first_metrics = metrics_by_task.get(first_task_no, {})
        for tno in task_no_list[1:]:
            m_dict = metrics_by_task.get(tno)
            if not m_dict:
                continue
            task_delta = {}
            for key in ["performance_score", "fcp", "lcp", "cls", "ttfb", "tbt", "si", "tti", "inp"]:
                f_val = first_metrics.get(key)
                t_val = m_dict.get(key)
                if f_val is not None and t_val is not None:
                    task_delta[key] = round(t_val - f_val, 4)
            delta[tno] = task_delta

        pages_result.append({
            "url": page_url,
            "page_name": url_page_names.get(page_url),
            "metrics_by_task": metrics_by_task,
            "delta": delta,
        })

    return {
        "tasks": tasks_info,
        "pages": pages_result,
    }


@router.get(
    "/group-overview",
    summary="采集组总览",
    description="返回指定采集组的数值指标均值、样本量、基线状态，以及按页面 URL 聚合的组均值。",
)
def get_group_overview(
    group_no: str = Query(..., description="采集组编号"),
    db: Session = Depends(get_db_session),
):
    group = db.query(TaskGroup).filter(TaskGroup.group_no == group_no).first()
    if not group:
        raise HTTPException(status_code=404, detail="Task group not found")

    tasks = db.query(Task).filter(Task.group_no == group.group_no).all()
    task_nos = [t.task_no for t in tasks]
    task_statuses = [t.status for t in tasks]
    completed_tasks = len([s for s in task_statuses if s == TaskStatus.COMPLETED])

    if not task_nos:
        return {
            "group": {
                "group_no": group.group_no,
                "group_name": group.group_name,
                "repeat_count": group.repeat_count,
                "status": group.status,
                "completed_tasks": 0,
                "total_tasks": 0,
                "completion_rate": 0,
            },
            "overall_metrics": {},
            "baseline": {},
            "categories": {},
            "audits": {},
            "pages": [],
        }

    pages = db.query(Page).filter(Page.task_no.in_(task_nos), Page.report_id.isnot(None)).all()
    if not pages:
        return {
            "group": {
                "group_no": group.group_no,
                "group_name": group.group_name,
                "repeat_count": group.repeat_count,
                "status": group.status,
                "completed_tasks": completed_tasks,
                "total_tasks": len(task_nos),
                "completion_rate": round(completed_tasks / len(task_nos), 4) if task_nos else 0,
            },
            "overall_metrics": {},
            "baseline": {},
            "categories": {},
            "audits": {},
            "pages": [],
            "message": "No completed page reports in this group",
        }

    page_ids = [p.id for p in pages]
    report_ids = [p.report_id for p in pages if p.report_id is not None]
    metrics = db.query(LhrCwvMetrics).filter(LhrCwvMetrics.page_id.in_(page_ids)).all()

    metric_keys = ["performance_score", "fcp", "lcp", "cls", "ttfb", "tbt", "si", "tti", "inp"]

    def aggregate_metric_list(metric_rows: list) -> dict:
        agg = {}
        for key in metric_keys:
            vals = [getattr(m, key) for m in metric_rows if getattr(m, key) is not None]
            if not vals:
                continue
            agg[key] = {
                "avg": round(sum(vals) / len(vals), 4),
                "sample_count": len(vals),
            }
        return agg

    overall_metrics = aggregate_metric_list(metrics)
    baseline = {
        key: baseline_eval(key, value.get("avg"))
        for key, value in overall_metrics.items()
    }

    category_rows = []
    if report_ids:
        category_rows = db.query(LhrCategoryScore).filter(LhrCategoryScore.report_id.in_(report_ids)).all()
    categories = defaultdict(list)
    for row in category_rows:
        if row.score_int is not None:
            categories[row.category].append(row.score_int)
    category_summary = {
        cat: {"avg": round(sum(vals) / len(vals), 2), "sample_count": len(vals)}
        for cat, vals in categories.items()
        if vals
    }

    audit_rows = []
    if report_ids:
        audit_rows = db.query(LhrAuditResult).filter(
            LhrAuditResult.report_id.in_(report_ids),
            LhrAuditResult.numeric_value.isnot(None),
        ).all()
    audits = defaultdict(list)
    for row in audit_rows:
        audits[row.audit_id].append(row.numeric_value)
    audit_summary = {
        audit_id: {"avg": round(sum(vals) / len(vals), 4), "sample_count": len(vals)}
        for audit_id, vals in audits.items()
        if vals
    }

    page_map = defaultdict(list)
    page_name_map = {}
    page_id_map = {p.id: p for p in pages}
    for m in metrics:
        page = page_id_map.get(m.page_id)
        if not page:
            continue
        key = (page.url, page.device_type or "unknown")
        page_map[key].append(m)
        if page.page_name and key not in page_name_map:
            page_name_map[key] = page.page_name

    pages_result = []
    for (url, device_type), metric_rows in page_map.items():
        metric_avg = aggregate_metric_list(metric_rows)
        page_baseline = {
            key: baseline_eval(key, value.get("avg"))
            for key, value in metric_avg.items()
        }
        pages_result.append(
            {
                "url": url,
                "page_name": page_name_map.get((url, device_type)),
                "device_type": device_type,
                "metrics": metric_avg,
                "baseline": page_baseline,
            }
        )

    pages_result.sort(key=lambda x: x["url"])

    return {
        "group": {
            "group_no": group.group_no,
            "group_name": group.group_name,
            "repeat_count": group.repeat_count,
            "status": group.status,
            "completed_tasks": completed_tasks,
            "total_tasks": len(task_nos),
            "completion_rate": round(completed_tasks / len(task_nos), 4) if task_nos else 0,
        },
        "overall_metrics": overall_metrics,
        "baseline": baseline,
        "categories": category_summary,
        "audits": audit_summary,
        "pages": pages_result,
    }


@router.get(
    "/group-trend",
    summary="采集组趋势",
    description="按组创建时间返回组均值趋势，便于在组维度 Tab 展示长期波动。",
)
def get_group_trend(
    days: int = Query(default=30, ge=1, le=180),
    db: Session = Depends(get_db_session),
):
    since = datetime.utcnow() - timedelta(days=days)
    groups = (
        db.query(TaskGroup)
        .filter(TaskGroup.created_at >= since)
        .order_by(TaskGroup.created_at.asc())
        .all()
    )
    trend = []
    for g in groups:
        page_ids_sub = (
            db.query(Page.id)
            .join(Task, Page.task_no == Task.task_no)
            .filter(Task.group_no == g.group_no, Page.report_id.isnot(None))
            .subquery()
        )
        metrics = db.query(LhrCwvMetrics).filter(LhrCwvMetrics.page_id.in_(page_ids_sub)).all()
        if not metrics:
            continue
        perf_vals = [m.performance_score for m in metrics if m.performance_score is not None]
        lcp_vals = [m.lcp for m in metrics if m.lcp is not None]
        cls_vals = [m.cls for m in metrics if m.cls is not None]
        inp_vals = [m.inp for m in metrics if m.inp is not None]
        point = {
            "group_no": g.group_no,
            "group_name": g.group_name,
            "created_at": g.created_at.isoformat() if g.created_at else None,
            "performance_score": round(sum(perf_vals) / len(perf_vals), 2) if perf_vals else None,
            "lcp": round(sum(lcp_vals) / len(lcp_vals), 2) if lcp_vals else None,
            "cls": round(sum(cls_vals) / len(cls_vals), 4) if cls_vals else None,
            "inp": round(sum(inp_vals) / len(inp_vals), 2) if inp_vals else None,
            "sample_count": len(metrics),
        }
        point["baseline"] = {
            "performance_score": baseline_eval("performance_score", point["performance_score"]),
            "lcp": baseline_eval("lcp", point["lcp"]),
            "cls": baseline_eval("cls", point["cls"]),
            "inp": baseline_eval("inp", point["inp"]),
        }
        trend.append(point)

    return {
        "period": f"last {days} days",
        "data_points": len(trend),
        "trend": trend,
    }


@router.get(
    "/group-comparison",
    summary="采集组横向对比",
    description="按多个组编号对同一 URL 的组均值进行对比，以第一个组为基准返回 delta。",
)
def get_group_comparison(
    group_nos: str = Query(..., description="逗号分隔的采集组编号列表"),
    db: Session = Depends(get_db_session),
):
    group_no_list = [g.strip() for g in group_nos.split(",") if g.strip()]
    if not group_no_list:
        return {"groups": [], "pages": [], "message": "No group_nos provided"}

    groups = db.query(TaskGroup).filter(TaskGroup.group_no.in_(group_no_list)).all()
    group_map = {g.group_no: g for g in groups}

    group_page_metrics = {}
    for group_no in group_no_list:
        g = group_map.get(group_no)
        if not g:
            continue
        rows = (
            db.query(Page.url, Page.page_name, Page.device_type, LhrCwvMetrics)
            .join(Task, Page.task_no == Task.task_no)
            .join(LhrCwvMetrics, LhrCwvMetrics.page_id == Page.id)
            .filter(Task.group_no == g.group_no, Page.report_id.isnot(None))
            .all()
        )
        url_map = defaultdict(list)
        page_name_map = {}
        for url, page_name, device_type, metric in rows:
            key = (url, device_type or "unknown")
            url_map[key].append(metric)
            if page_name and key not in page_name_map:
                page_name_map[key] = page_name

        metric_keys = ["performance_score", "fcp", "lcp", "cls", "ttfb", "tbt", "si", "tti", "inp"]
        page_result = {}
        for key, metric_rows in url_map.items():
            metric_avg = {}
            for mk in metric_keys:
                vals = [getattr(m, mk) for m in metric_rows if getattr(m, mk) is not None]
                if vals:
                    metric_avg[mk] = round(sum(vals) / len(vals), 4)
            page_result[key] = {
                "page_name": page_name_map.get(key),
                "metrics": metric_avg,
                "sample_count": len(metric_rows),
                "baseline": {
                    mk: baseline_eval(mk, metric_avg.get(mk))
                    for mk in metric_avg.keys()
                },
            }
        group_page_metrics[group_no] = page_result

    all_keys = set()
    for v in group_page_metrics.values():
        all_keys.update(v.keys())

    pages = []
    first_group = group_no_list[0] if group_no_list else None
    for key in sorted(all_keys):
        url, device_type = key
        metrics_by_group = {}
        for group_no in group_no_list:
            page_data = group_page_metrics.get(group_no, {}).get(key)
            if page_data:
                metrics_by_group[group_no] = page_data
        base_metrics = (metrics_by_group.get(first_group) or {}).get("metrics", {})
        delta = {}
        for group_no in group_no_list[1:]:
            current = (metrics_by_group.get(group_no) or {}).get("metrics", {})
            metric_delta = {}
            for mk, base_val in base_metrics.items():
                cur_val = current.get(mk)
                if cur_val is not None and base_val is not None:
                    metric_delta[mk] = round(cur_val - base_val, 4)
            if metric_delta:
                delta[group_no] = metric_delta
        pages.append(
            {
                "url": url,
                "device_type": device_type,
                "metrics_by_group": metrics_by_group,
                "delta": delta,
            }
        )

    groups_info = [
        {
            "group_no": gno,
            "group_name": group_map[gno].group_name if gno in group_map else None,
            "created_at": group_map[gno].created_at.isoformat() if gno in group_map and group_map[gno].created_at else None,
            "repeat_count": group_map[gno].repeat_count if gno in group_map else None,
            "status": group_map[gno].status if gno in group_map else None,
        }
        for gno in group_no_list
    ]
    return {
        "groups": groups_info,
        "pages": pages,
    }


def _group_page_metrics_query(
    db: Session,
    since: datetime,
    url: Optional[str] = None,
    device_type: Optional[str] = None,
):
    query = (
        db.query(LhrCwvMetrics, Page, Task, TaskGroup)
        .join(Page, LhrCwvMetrics.page_id == Page.id)
        .join(Task, Page.task_no == Task.task_no)
        .join(TaskGroup, Task.group_no == TaskGroup.group_no)
        .filter(
            Task.group_no.isnot(None),
            LhrCwvMetrics.created_at >= since,
        )
    )
    if url:
        query = query.filter(Page.url == url)
    if device_type:
        query = query.filter(Page.device_type == device_type)
    return query


@router.get(
    "/group-pages",
    summary="组内页面列表",
    description="返回指定时间范围内所有组任务涉及的页面集合（URL+设备去重）。",
)
def get_group_pages(
    days: int = Query(default=30, ge=1, le=90),
    db: Session = Depends(get_db_session),
):
    since = datetime.utcnow() - timedelta(days=days)
    rows = _group_page_metrics_query(db=db, since=since).all()

    page_map = {}
    for _, page, _, _ in rows:
        key = (page.url, page.device_type or "unknown")
        if key not in page_map:
            page_map[key] = {
                "url": page.url,
                "page_name": page.page_name,
                "device_type": page.device_type or "unknown",
                "sample_count": 0,
                "last_collected_at": None,
            }
        page_map[key]["sample_count"] += 1

    for metric, page, _, _ in rows:
        key = (page.url, page.device_type or "unknown")
        last_val = page_map[key]["last_collected_at"]
        current = metric.created_at.isoformat() if metric.created_at else None
        if current and (last_val is None or current > last_val):
            page_map[key]["last_collected_at"] = current

    items = sorted(page_map.values(), key=lambda x: (x["url"], x["device_type"]))
    return {
        "period": f"last {days} days",
        "total": len(items),
        "items": items,
    }


@router.get(
    "/group-page-comparison",
    summary="组内页面环比",
    description="指定页面在组维度下的核心指标环比（本期 vs 上一期）。",
)
def get_group_page_comparison(
    url: str = Query(..., description="页面 URL（精确匹配）"),
    device_type: Optional[str] = Query(default=None, description="设备类型: desktop/mobile"),
    days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db_session),
):
    since = datetime.utcnow() - timedelta(days=days)
    rows = _group_page_metrics_query(
        db=db,
        since=since,
        url=url,
        device_type=device_type,
    ).all()

    metric_keys = ["performance_score", "fcp", "lcp", "cls", "ttfb", "tbt", "si", "tti", "inp"]

    group_map = {}
    for metric, _, _, group in rows:
        if not group:
            continue
        gno = group.group_no
        if gno not in group_map:
            group_map[gno] = {
                "group_no": gno,
                "group_name": group.group_name,
                "group_created_at": group.created_at,
                "metrics_rows": [],
            }
        group_map[gno]["metrics_rows"].append(metric)

    # 环比严格按组创建时间排序：当前组对比上一个组
    sorted_groups = sorted(
        group_map.values(),
        key=lambda x: x["group_created_at"] or datetime.min,
    )

    group_series = []
    for g in sorted_groups:
        metrics = {}
        metric_rows = g["metrics_rows"]
        for key in metric_keys:
            vals = [getattr(m, key) for m in metric_rows if getattr(m, key) is not None]
            if vals:
                metrics[key] = round(sum(vals) / len(vals), 4)
        group_series.append(
            {
                "group_no": g["group_no"],
                "group_name": g["group_name"],
                "group_created_at": g["group_created_at"].isoformat() if g["group_created_at"] else None,
                "sample_count": len(metric_rows),
                "metrics": metrics,
            }
        )

    latest = group_series[-1] if group_series else None
    previous = group_series[-2] if len(group_series) > 1 else None
    current_metrics = latest["metrics"] if latest else {}
    previous_metrics = previous["metrics"] if previous else {}
    diff = calc_metric_diff_loose(current_metrics, previous_metrics)

    return {
        "url": url,
        "device_type": device_type,
        "period": f"last {days} days",
        "comparison_type": "group_average_by_group_created_at",
        "group_count": len(group_series),
        "current_group": latest,
        "previous_group": previous,
        "current_metrics": current_metrics,
        "previous_metrics": previous_metrics,
        "diff": diff,
        "series": group_series,
    }


@router.get(
    "/group-page-trend",
    summary="组内页面趋势",
    description="指定页面在时间范围内的组内均值趋势（按采集时间序列）。",
)
def get_group_page_trend(
    url: str = Query(..., description="页面 URL（精确匹配）"),
    device_type: Optional[str] = Query(default=None, description="设备类型: desktop/mobile"),
    days: int = Query(default=30, ge=1, le=90),
    db: Session = Depends(get_db_session),
):
    since = datetime.utcnow() - timedelta(days=days)
    rows = (
        _group_page_metrics_query(
            db=db,
            since=since,
            url=url,
            device_type=device_type,
        )
        .order_by(TaskGroup.created_at.asc())
        .all()
    )

    metric_keys = ["performance_score", "fcp", "lcp", "cls", "ttfb", "tbt", "si", "tti", "inp"]
    grouped_rows = defaultdict(list)
    group_meta = {}

    for metric, _, _, group in rows:
        if not group:
            continue
        grouped_rows[group.group_no].append(metric)
        if group.group_no not in group_meta:
            group_meta[group.group_no] = {
                "group_name": group.group_name,
                "group_created_at": group.created_at,
            }

    sorted_group_nos = sorted(
        grouped_rows.keys(),
        key=lambda gno: group_meta[gno]["group_created_at"] or datetime.min,
    )

    trend = []
    for group_no in sorted_group_nos:
        metrics_rows = grouped_rows[group_no]
        avg_metrics = {}
        for key in metric_keys:
            vals = [getattr(m, key) for m in metrics_rows if getattr(m, key) is not None]
            if vals:
                avg_metrics[key] = round(sum(vals) / len(vals), 4)
        point = {
            "timestamp": (
                group_meta[group_no]["group_created_at"].isoformat()
                if group_meta[group_no]["group_created_at"]
                else None
            ),
            "group_no": group_no,
            "group_name": group_meta[group_no]["group_name"],
            "sample_count": len(metrics_rows),
            "metrics": avg_metrics,
        }
        # 兼容前端现有读取方式（d[key]），同时保留 metrics 对象
        point.update(avg_metrics)
        trend.append(point)

    return {
        "url": url,
        "device_type": device_type,
        "period": f"last {days} days",
        "trend_type": "group_average_by_group_created_at",
        "data_points": len(trend),
        "trend": trend,
    }


@router.get(
    "/group-page-sources",
    summary="组内页面数据来源",
    description="返回页面分析使用到的数据来源（组编号、任务数、样本数、时间范围）。",
)
def get_group_page_sources(
    url: str = Query(..., description="页面 URL（精确匹配）"),
    device_type: Optional[str] = Query(default=None, description="设备类型: desktop/mobile"),
    days: int = Query(default=30, ge=1, le=90),
    db: Session = Depends(get_db_session),
):
    since = datetime.utcnow() - timedelta(days=days)
    rows = _group_page_metrics_query(
        db=db,
        since=since,
        url=url,
        device_type=device_type,
    ).all()

    group_map = {}
    metric_keys = ["performance_score", "fcp", "lcp", "cls", "ttfb", "tbt", "si", "tti", "inp"]
    for metric, _, task, group in rows:
        if not group:
            continue
        gno = group.group_no
        if gno not in group_map:
            group_map[gno] = {
                "group_no": gno,
                "group_name": group.group_name,
                "task_nos": set(),
                "sample_count": 0,
                "first_collected_at": metric.created_at,
                "last_collected_at": metric.created_at,
                "metrics_rows": [],
            }
        item = group_map[gno]
        item["task_nos"].add(task.task_no if task else metric.task_no)
        item["sample_count"] += 1
        item["metrics_rows"].append(metric)
        if metric.created_at and item["first_collected_at"] and metric.created_at < item["first_collected_at"]:
            item["first_collected_at"] = metric.created_at
        if metric.created_at and item["last_collected_at"] and metric.created_at > item["last_collected_at"]:
            item["last_collected_at"] = metric.created_at

    sources = []
    for _, item in sorted(group_map.items(), key=lambda x: x[0]):
        group_obj = db.query(TaskGroup).filter(TaskGroup.group_no == item["group_no"]).first()
        metrics_rows = item.get("metrics_rows", [])
        avg_metrics = {}
        for key in metric_keys:
            vals = [getattr(m, key) for m in metrics_rows if getattr(m, key) is not None]
            if vals:
                avg_metrics[key] = round(sum(vals) / len(vals), 4)
        sources.append(
            {
                "group_no": item["group_no"],
                "group_name": item["group_name"],
                "status": group_obj.status if group_obj else None,
                "task_count": len(item["task_nos"]),
                "sample_count": item["sample_count"],
                "first_collected_at": item["first_collected_at"].isoformat() if item["first_collected_at"] else None,
                "last_collected_at": item["last_collected_at"].isoformat() if item["last_collected_at"] else None,
                "task_nos": sorted(list(item["task_nos"])),
                "avg_metrics": avg_metrics,
            }
        )

    return {
        "url": url,
        "device_type": device_type,
        "period": f"last {days} days",
        "total_groups": len(sources),
        "sources": sources,
    }
