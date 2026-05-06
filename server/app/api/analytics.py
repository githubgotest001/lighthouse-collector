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
from app.models.task import Page, Task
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
