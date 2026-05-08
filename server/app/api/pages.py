from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime
import logging

from app.api.deps import get_db_session
from app.models.task import Page, Task, TaskStatus
from app.schemas.page import PageResponse, PageUpdate
from app.services.task_service import TaskService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get(
    "/{page_id}",
    response_model=PageResponse,
    summary="页面详情",
    description="根据页面 ID 获取页面详情，包括 URL、状态、设备类型、关联报告 ID 等信息。",
)
def get_page(page_id: int, db: Session = Depends(get_db_session)):
    page = TaskService.get_page_by_id(db, page_id)
    if not page:
        logger.warning(f"Page not found: {page_id}")
        raise HTTPException(status_code=404, detail="Page not found")
    return page


@router.post(
    "/{page_id}/status",
    response_model=PageResponse,
    summary="更新页面状态",
    description="更新页面采集状态，支持同时设置 report_id 和 error_message。状态变为 running 时记录开始时间，变为 completed/failed 时记录完成时间。",
)
def update_page_status(
    page_id: int,
    update_data: PageUpdate,
    db: Session = Depends(get_db_session)
):
    page = TaskService.get_page_by_id(db, page_id)
    if not page:
        logger.warning(f"Page not found: {page_id}")
        raise HTTPException(status_code=404, detail="Page not found")

    if update_data.status:
        page.status = update_data.status
        if update_data.status == TaskStatus.RUNNING:
            now = datetime.utcnow()
            page.started_at = now
            # 借助 page 切换作为天然心跳，刷新所属 task 的 locked_at，
            # 防止长任务被 reset_timeout_tasks 误判超时
            db.query(Task).filter(Task.task_no == page.task_no).update(
                {"locked_at": now}, synchronize_session=False
            )
        elif update_data.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            page.completed_at = datetime.utcnow()

    if update_data.report_id:
        page.report_id = update_data.report_id

    if update_data.error_message:
        page.error_message = update_data.error_message

    db.commit()
    db.refresh(page)
    logger.info(f"Page {page_id} status updated: {update_data.status}")
    return page
