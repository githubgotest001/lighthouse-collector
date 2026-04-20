from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
import logging

from app.api.deps import get_db_session
from app.models.task import Page, TaskStatus
from app.schemas.page import PageResponse, PageUpdate
from app.services.task_service import TaskService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/{page_id}", response_model=PageResponse)
def get_page(page_id: int, db: Session = Depends(get_db_session)):
    """获取页面详情"""
    page = TaskService.get_page_by_id(db, page_id)
    if not page:
        logger.warning(f"Page not found: {page_id}")
        raise HTTPException(status_code=404, detail="Page not found")
    return page


@router.put("/{page_id}/status", response_model=PageResponse)
def update_page_status(
    page_id: int,
    update_data: PageUpdate,
    db: Session = Depends(get_db_session)
):
    """更新页面采集状态"""
    page = TaskService.get_page_by_id(db, page_id)
    if not page:
        logger.warning(f"Page not found: {page_id}")
        raise HTTPException(status_code=404, detail="Page not found")

    if update_data.status:
        page.status = update_data.status
        if update_data.status == TaskStatus.RUNNING:
            from datetime import datetime
            page.started_at = datetime.utcnow()
        elif update_data.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            from datetime import datetime
            page.completed_at = datetime.utcnow()

    if update_data.report_id:
        page.report_id = update_data.report_id

    if update_data.error_message:
        page.error_message = update_data.error_message

    db.commit()
    db.refresh(page)
    logger.info(f"Page {page_id} status updated: {update_data.status}")
    return page


@router.get("/task/{task_no}", response_model=List[PageResponse])
def get_pages_by_task_no(task_no: str, db: Session = Depends(get_db_session)):
    """获取任务关联的页面列表"""
    pages = TaskService.get_pages_by_task_no(db, task_no)
    return pages
