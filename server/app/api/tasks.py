from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime
from typing import List, Optional
import logging

from app.api.deps import get_db_session, get_cms_db_session
from app.models.task import Task, Page, TaskStatus, DeviceType
from app.models.client import Client
from app.schemas.task import (
    TaskCreate,
    TaskResponse,
    TaskUpdate,
    TaskClaim,
    TaskBatchCreate,
    TaskListResponse,
    CmsSiteLinkListResponse,
)
from app.schemas.page import PageResponse
from app.services.task_service import TaskService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/create",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="创建任务",
    description="创建单个采集任务，自动生成 task_no（yyyymmddnnn 格式）。可通过 url 字段或 pages 列表指定目标页面，省略 pages 时自动基于 url 创建单条页面记录。",
)
def create_task(task_data: TaskCreate, db: Session = Depends(get_db_session)):
    pages_data = [p.model_dump(exclude_none=True) for p in task_data.pages] if task_data.pages else None
    task, pages = TaskService.create_task(
        db=db,
        default_url=task_data.url,
        task_name=task_data.task_name,
        priority=task_data.priority,
        device_type=task_data.device_type,
        throttling_profile=task_data.throttling_profile,
        screen_emulation=task_data.screen_emulation,
        pages_data=pages_data,
    )
    logger.info(f"Task created: {task.task_no}, {len(pages)} pages")
    return task


@router.post(
    "/batch",
    response_model=List[TaskResponse],
    status_code=status.HTTP_201_CREATED,
    summary="批量创建任务",
    description="批量创建采集任务，每个 URL 对应一个任务。可选择性提供 task_names 列表为每个任务指定名称。所有任务共享相同的 device_type、throttling_profile、screen_emulation 和 pages 配置。",
)
def create_tasks_batch(batch_data: TaskBatchCreate, db: Session = Depends(get_db_session)):
    pages_data = [p.model_dump(exclude_none=True) for p in batch_data.pages] if batch_data.pages else None
    tasks = []
    for i, url in enumerate(batch_data.urls):
        task_name = None
        if batch_data.task_names and i < len(batch_data.task_names):
            task_name = batch_data.task_names[i]
        task, pages = TaskService.create_task(
            db=db,
            default_url=url,
            task_name=task_name,
            priority=batch_data.priority,
            device_type=batch_data.device_type,
            throttling_profile=batch_data.throttling_profile,
            screen_emulation=batch_data.screen_emulation,
            pages_data=pages_data,
        )
        tasks.append(task)
    logger.info(f"Batch created {len(tasks)} tasks")
    return tasks


@router.post(
    "/claim",
    response_model=List[TaskResponse],
    summary="抢占任务",
    description="Collector 节点抢占待执行任务。使用 FOR UPDATE SKIP LOCKED 行级锁，多节点并发抢占同一任务时只有一个成功。按优先级降序、创建时间升序分配。",
)
def claim_tasks(claim_data: TaskClaim, db: Session = Depends(get_db_session)):
    logger.info(f"Client {claim_data.client_id} claiming {claim_data.count} tasks")

    client = db.query(Client).filter(Client.id == claim_data.client_id).first()
    if not client:
        logger.warning(f"Claim request from unknown client: {claim_data.client_id}")
        raise HTTPException(status_code=404, detail="Client not found")

    tasks, _ = TaskService.claim_tasks(db, claim_data.client_id, claim_data.count)

    logger.info(f"Client {claim_data.client_id} claimed {len(tasks)} tasks")
    return tasks


@router.get(
    "/list",
    response_model=TaskListResponse,
    summary="任务列表",
    description="获取任务列表，支持按状态和客户端 ID 筛选，返回总数和分页数据。",
)
def list_tasks(
    skip: int = 0,
    limit: int = 100,
    status_filter: TaskStatus = None,
    client_id: int = None,
    db: Session = Depends(get_db_session)
):
    query = db.query(Task)

    if status_filter:
        query = query.filter(Task.status == status_filter)
    if client_id:
        query = query.filter(Task.client_id == client_id)

    total = query.count()
    items = query.order_by(Task.created_at.desc()).offset(skip).limit(limit).all()

    logger.debug(f"Listed {len(items)} tasks (total: {total})")
    return TaskListResponse(total=total, items=items)


@router.get(
    "/detail/no/{task_no}",
    response_model=TaskResponse,
    summary="按任务编号查详情",
    description="根据 task_no（如 20260417001）获取任务详情。",
)
def get_task_by_no(task_no: str, db: Session = Depends(get_db_session)):
    task = db.query(Task).filter(Task.task_no == task_no).first()
    if not task:
        logger.warning(f"Task not found: {task_no}")
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.get(
    "/{task_no}/pages",
    response_model=List[PageResponse],
    summary="获取任务关联页面",
    description="获取指定任务编号关联的所有页面列表，每个页面包含 URL、状态、设备类型等信息。",
)
def get_task_pages(task_no: str, db: Session = Depends(get_db_session)):
    task = db.query(Task).filter(Task.task_no == task_no).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    pages = TaskService.get_pages_by_task_no(db, task.task_no)
    return pages


@router.post(
    "/{task_no}/status",
    response_model=TaskResponse,
    summary="更新任务状态",
    description="更新任务及其所有关联页面的状态。状态变为 running 时记录开始时间，变为 completed/failed 时记录完成时间。可同时附带 error_message。",
)
def update_task_status(
    task_no: str,
    update_data: TaskUpdate,
    db: Session = Depends(get_db_session)
):
    task = db.query(Task).filter(Task.task_no == task_no).first()
    if not task:
        logger.warning(f"Task not found for status update: {task_no}")
        raise HTTPException(status_code=404, detail="Task not found")

    if update_data.status:
        old_status = task.status
        task.status = update_data.status
        if update_data.status == TaskStatus.RUNNING:
            task.started_at = datetime.utcnow()
        elif update_data.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            task.completed_at = datetime.utcnow()
        logger.info(f"Task {task.task_no} status: {old_status} -> {update_data.status}")

    if update_data.error_message:
        task.error_message = update_data.error_message
        logger.error(f"Task {task.task_no} error: {update_data.error_message}")

    pages = db.query(Page).filter(Page.task_no == task.task_no).all()
    for page in pages:
        if update_data.status:
            page.status = update_data.status
            if update_data.status == TaskStatus.RUNNING:
                page.started_at = datetime.utcnow()
            elif update_data.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
                page.completed_at = datetime.utcnow()
        if update_data.error_message:
            page.error_message = update_data.error_message

    db.commit()
    db.refresh(task)
    return task


@router.get(
    "/detail/{task_id}",
    response_model=TaskResponse,
    summary="按数字ID查详情",
    description="根据任务数字 ID 获取任务详情。",
)
def get_task(task_id: int, db: Session = Depends(get_db_session)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        logger.warning(f"Task not found: {task_id}")
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.get(
    "/import/cms-site-links",
    response_model=CmsSiteLinkListResponse,
    summary="查询 CMS 站点链接",
    description="从 CMS 数据源查询 cms_site_link 表，支持按 region_id、language_id、url_position 和关键词筛选，用于创建任务时一键导入 URL。",
)
def list_cms_site_links(
    region_id: Optional[int] = Query(None, ge=1, description="区域 ID"),
    language_id: Optional[int] = Query(None, ge=1, description="语言 ID"),
    url_position: Optional[str] = Query(None, description="URL 位置（home/activity/product/blog）"),
    keyword: Optional[str] = Query(None, description="URL/路径/slug 关键词模糊匹配"),
    cms_db: Session = Depends(get_cms_db_session),
):
    try:
        where_clauses = [
            "deleted = b'0'",
        ]
        params = {}

        if region_id is not None:
            where_clauses.append("region_id = :region_id")
            params["region_id"] = region_id

        if language_id is not None:
            where_clauses.append("language_id = :language_id")
            params["language_id"] = language_id

        if url_position:
            where_clauses.append("url_position = :url_position")
            params["url_position"] = url_position

        if keyword:
            where_clauses.append("(url LIKE :keyword OR path LIKE :keyword OR slug LIKE :keyword)")
            params["keyword"] = f"%{keyword}%"

        where_sql = " AND ".join(where_clauses)

        count_sql = text(f"SELECT COUNT(1) AS total FROM cms_site_link WHERE {where_sql}")
        total = cms_db.execute(count_sql, params).scalar() or 0

        data_sql = text(
            f"""
            SELECT
                id,
                region_id,
                language_id,
                url,
                path,
                slug,
                url_position,
                gen_type
            FROM cms_site_link
            WHERE {where_sql}
            ORDER BY id DESC
            """
        )
        rows = cms_db.execute(data_sql, params).mappings().all()
        items = [dict(row) for row in rows]

        logger.info(
            "Fetched cms_site_link: region_id=%s language_id=%s count=%s",
            region_id,
            language_id,
            len(items),
        )
        return {"total": total, "items": items}
    except Exception as exc:
        logger.error("Failed to query cms_site_link: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to query cms_site_link")
