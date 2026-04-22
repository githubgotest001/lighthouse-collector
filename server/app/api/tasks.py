from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime
from typing import List, Optional
import logging

from app.api.deps import get_db_session
from app.models.task import Task, Page, TaskStatus, DeviceType
from app.models.client import Client
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate, TaskClaim, TaskBatchCreate, TaskListResponse
from app.schemas.page import PageResponse
from app.services.task_service import TaskService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/create", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(task_data: TaskCreate, db: Session = Depends(get_db_session)):
    """创建单个采集任务（自动生成 taskNo 和 page）"""
    pages_data = [p.model_dump(exclude_none=True) for p in task_data.pages] if task_data.pages else None
    task, pages = TaskService.create_task(
        db=db,
        url=task_data.url,
        priority=task_data.priority,
        device_type=task_data.device_type,
        throttling_profile=task_data.throttling_profile,
        screen_emulation=task_data.screen_emulation,
        pages_data=pages_data,
    )
    logger.info(f"Task created: {task.task_no} for URL: {task_data.url}, {len(pages)} pages")
    return task


@router.post("/batch", response_model=List[TaskResponse], status_code=status.HTTP_201_CREATED)
def create_tasks_batch(batch_data: TaskBatchCreate, db: Session = Depends(get_db_session)):
    """批量创建采集任务"""
    pages_data = [p.model_dump(exclude_none=True) for p in batch_data.pages] if batch_data.pages else None
    tasks = []
    for url in batch_data.urls:
        task, pages = TaskService.create_task(
            db=db,
            url=url,
            priority=batch_data.priority,
            device_type=batch_data.device_type,
            throttling_profile=batch_data.throttling_profile,
            screen_emulation=batch_data.screen_emulation,
            pages_data=pages_data,
        )
        tasks.append(task)
    logger.info(f"Batch created {len(tasks)} tasks")
    return tasks


@router.post("/claim", response_model=List[TaskResponse])
def claim_tasks(claim_data: TaskClaim, db: Session = Depends(get_db_session)):
    """抢占任务"""
    logger.info(f"Client {claim_data.client_id} claiming {claim_data.count} tasks")
    client = db.query(Client).filter(Client.id == claim_data.client_id).first()
    if not client:
        logger.warning(f"Claim request from unknown client: {claim_data.client_id}")
        raise HTTPException(status_code=404, detail="Client not found")

    result = db.execute(
        text("""
            SELECT id FROM lhr_task
            WHERE status = 'pending'
            ORDER BY priority DESC, created_at ASC
            LIMIT :count
            FOR UPDATE SKIP LOCKED
        """),
        {"count": claim_data.count}
    )
    task_ids = [row[0] for row in result]

    if not task_ids:
        logger.debug(f"No pending tasks available for client {claim_data.client_id}")
        return []

    now = datetime.utcnow()
    tasks = db.query(Task).filter(Task.id.in_(task_ids)).all()
    for task in tasks:
        task.status = TaskStatus.ASSIGNED
        task.client_id = claim_data.client_id
        task.locked_at = now

    task_nos = [t.task_no for t in tasks]
    pages = db.query(Page).filter(Page.task_no.in_(task_nos)).all()
    for page in pages:
        page.status = TaskStatus.ASSIGNED
        page.client_id = claim_data.client_id

    db.commit()
    for task in tasks:
        db.refresh(task)

    logger.info(f"Client {claim_data.client_id} claimed {len(tasks)} tasks")
    return tasks


# 固定路径必须在动态路径 /{task_no}/pages 和 /{task_id} 之前

@router.get("/list", response_model=TaskListResponse)
def list_tasks(
    skip: int = 0,
    limit: int = 100,
    status_filter: TaskStatus = None,
    client_id: int = None,
    url_contains: str = None,
    db: Session = Depends(get_db_session)
):
    """获取任务列表（支持筛选）"""
    query = db.query(Task)

    if status_filter:
        query = query.filter(Task.status == status_filter)
    if client_id:
        query = query.filter(Task.client_id == client_id)
    if url_contains:
        query = query.filter(Task.url.contains(url_contains))

    total = query.count()
    items = query.order_by(Task.created_at.desc()).offset(skip).limit(limit).all()

    logger.debug(f"Listed {len(items)} tasks (total: {total})")
    return TaskListResponse(total=total, items=items)


@router.get("/detail/no/{task_no}", response_model=TaskResponse)
def get_task_by_no(task_no: str, db: Session = Depends(get_db_session)):
    """获取任务详情（按 task_no）"""
    task = db.query(Task).filter(Task.task_no == task_no).first()
    if not task:
        logger.warning(f"Task not found: {task_no}")
        raise HTTPException(status_code=404, detail="Task not found")
    return task


# ---- 以下为 collector 调用的接口，参数统一使用 task_no ----

@router.get("/{task_no}/pages", response_model=List[PageResponse])
def get_task_pages(task_no: str, db: Session = Depends(get_db_session)):
    """获取任务关联的页面列表"""
    task = db.query(Task).filter(Task.task_no == task_no).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    pages = TaskService.get_pages_by_task_no(db, task.task_no)
    return pages


@router.post("/{task_no}/status", response_model=TaskResponse)
def update_task_status(
    task_no: str,
    update_data: TaskUpdate,
    db: Session = Depends(get_db_session)
):
    """更新任务状态"""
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


# 数字 ID 的 detail 放在所有 /{task_no}* 之后，避免冲突

@router.get("/detail/{task_id}", response_model=TaskResponse)
def get_task(task_id: int, db: Session = Depends(get_db_session)):
    """获取任务详情（按数字 ID）"""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        logger.warning(f"Task not found: {task_id}")
        raise HTTPException(status_code=404, detail="Task not found")
    return task
