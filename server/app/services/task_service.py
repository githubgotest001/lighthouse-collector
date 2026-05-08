from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime, timedelta, date
from typing import List, Optional, Tuple
import logging

from app.models.task import Task, Page, TaskStatus, DeviceType
from app.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


class TaskService:
    """任务服务"""

    @staticmethod
    def generate_task_no(db: Session) -> str:
        """生成任务编号: yyyymmddnnn，nnn 从 001 开始，每日重置"""
        today = date.today()
        date_str = today.strftime("%Y%m%d")

        # 查询今天最大的序号
        result = db.execute(
            text("""
                SELECT task_no FROM lhr_task
                WHERE task_no LIKE :prefix
                ORDER BY task_no DESC
                LIMIT 1
            """),
            {"prefix": f"{date_str}%"}
        ).fetchone()

        if result:
            last_no = result[0]
            seq = int(last_no[-3:]) + 1
        else:
            seq = 1

        return f"{date_str}{seq:03d}"

    @staticmethod
    def create_task(
        db: Session,
        default_url: str = "",
        task_name: Optional[str] = None,
        priority: int = 0,
        device_type: DeviceType = DeviceType.DESKTOP,
        throttling_profile: str = "SimulatedSlow4G",
        screen_emulation: dict = None,
        pages_data: List[dict] = None,
    ) -> Tuple[Task, List[Page]]:
        """创建任务及关联页面"""
        logger.info(
            "[create_task] params | default_url=%s | task_name=%s | priority=%s | device_type=%s | throttling_profile=%s | "
            "screen_emulation=%s | pages_count=%s",
            default_url,
            task_name,
            priority,
            device_type,
            throttling_profile,
            "set" if screen_emulation else "none",
            len(pages_data) if pages_data else 0,
        )
        task_no = TaskService.generate_task_no(db)

        task = Task(
            task_no=task_no,
            task_name=task_name,
            priority=priority,
            device_type=device_type,
            throttling_profile=throttling_profile,
            screen_emulation=screen_emulation,
            status=TaskStatus.PENDING,
        )
        db.add(task)
        # 先 flush，保证 task 的主键等字段生成（同时不触发大量 SELECT）
        db.flush()

        page_rows = []
        if pages_data:
            for page_data in pages_data:
                page_rows.append(
                    {
                        "task_no": task_no,
                        "url": page_data.get("url") or default_url or "",
                        "page_name": page_data.get("page_name"),
                        "page_path": page_data.get("page_path"),
                        "device_type": device_type if page_data.get("device_type") is None else page_data.get("device_type"),
                        "lighthouse_config": page_data.get("lighthouse_config"),
                        "status": TaskStatus.PENDING,
                    }
                )
        else:
            page_rows.append(
                {
                    "task_no": task_no,
                    "url": default_url or "",
                    "device_type": device_type,
                    "status": TaskStatus.PENDING,
                }
            )

        # 批量插入 pages，避免 100+ 次 add/flush/refresh 带来的往返开销
        db.bulk_insert_mappings(Page, page_rows)
        db.commit()
        db.refresh(task)

        logger.info("Task created: %s with %s pages", task_no, len(page_rows))
        # create_task 的调用方只需要任务对象；pages 返回空列表避免误用（如需 pages 可另查）
        return task, []

    @staticmethod
    def claim_tasks(db: Session, client_id: int) -> Tuple[List[Task], List[Page]]:
        """抢占单个任务（使用 FOR UPDATE SKIP LOCKED，每次仅返回 1 条）"""
        logger.info(f"Client {client_id} claiming 1 task")
        result = db.execute(
            text("""
                SELECT id FROM lhr_task
                WHERE status = 'pending'
                ORDER BY priority DESC, created_at ASC
                LIMIT 1
                FOR UPDATE SKIP LOCKED
            """)
        )
        task_ids = [row[0] for row in result]

        if not task_ids:
            logger.debug(f"No pending tasks available for client {client_id}")
            return [], []

        now = datetime.utcnow()
        tasks = db.query(Task).filter(Task.id.in_(task_ids)).all()
        for task in tasks:
            task.status = TaskStatus.ASSIGNED
            task.client_id = client_id
            task.locked_at = now

        # 获取关联的 pages
        task_nos = [t.task_no for t in tasks]
        pages = db.query(Page).filter(Page.task_no.in_(task_nos)).all()
        for page in pages:
            page.status = TaskStatus.ASSIGNED
            page.client_id = client_id

        db.commit()
        for task in tasks:
            db.refresh(task)
        for page in pages:
            db.refresh(page)

        logger.info(f"Client {client_id} claimed {len(tasks)} tasks: {[t.task_no for t in tasks]}")
        return tasks, pages

    @staticmethod
    def update_status(
        db: Session,
        task_id: int,
        status: TaskStatus,
        error_message: Optional[str] = None
    ) -> Optional[Task]:
        """更新任务状态"""
        task = db.query(Task).filter(Task.id == task_id).first()
        if not task:
            logger.warning(f"Task {task_id} not found for status update")
            return None

        old_status = task.status
        task.status = status

        if status == TaskStatus.RUNNING:
            task.started_at = datetime.utcnow()
        elif status == TaskStatus.COMPLETED:
            task.completed_at = datetime.utcnow()
        elif status == TaskStatus.FAILED:
            task.completed_at = datetime.utcnow()
            if error_message:
                task.error_message = error_message

        db.commit()
        db.refresh(task)
        logger.info(f"Task {task.task_no} status changed: {old_status} -> {status}")
        return task

    @staticmethod
    def update_page_status(
        db: Session,
        page_id: int,
        status: TaskStatus,
        report_id: Optional[int] = None,
        error_message: Optional[str] = None
    ) -> Optional[Page]:
        """更新页面采集状态

        当 status == RUNNING 时，顺手刷新所属 task 的 locked_at，
        借助"page 切换"作为天然心跳，防止长任务被 reset_timeout_tasks 误判超时。
        """
        page = db.query(Page).filter(Page.id == page_id).first()
        if not page:
            logger.warning(f"Page {page_id} not found")
            return None

        now = datetime.utcnow()
        page.status = status
        if status == TaskStatus.RUNNING:
            page.started_at = now
            db.query(Task).filter(Task.task_no == page.task_no).update(
                {"locked_at": now}, synchronize_session=False
            )
        elif status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            page.completed_at = now
            if report_id:
                page.report_id = report_id
            if error_message:
                page.error_message = error_message

        db.commit()
        db.refresh(page)
        return page

    @staticmethod
    def reset_timeout_tasks(db: Session, timeout_seconds: Optional[int] = None) -> int:
        """重置超时任务为 pending"""
        if timeout_seconds is None:
            timeout_seconds = settings.TASK_LOCK_TIMEOUT

        threshold = datetime.utcnow() - timedelta(seconds=timeout_seconds)

        # 先查询需要重置的任务（获取 task_nos）
        tasks_to_reset = db.query(Task).filter(
            Task.status.in_([TaskStatus.ASSIGNED, TaskStatus.RUNNING]),
            Task.locked_at < threshold
        ).with_for_update().all()

        if not tasks_to_reset:
            return 0

        task_nos = [t.task_no for t in tasks_to_reset]
        task_ids = [t.id for t in tasks_to_reset]

        # 重置任务
        db.query(Task).filter(Task.id.in_(task_ids)).update({
            "status": TaskStatus.PENDING,
            "client_id": None,
            "locked_at": None,
            "error_message": None,
        }, synchronize_session=False)

        # 重置关联页面
        if task_nos:
            db.query(Page).filter(
                Page.task_no.in_(task_nos),
                Page.status.in_([TaskStatus.ASSIGNED, TaskStatus.RUNNING])
            ).update({
                "status": TaskStatus.PENDING,
                "client_id": None,
            }, synchronize_session=False)

        db.commit()
        result = len(tasks_to_reset)
        if result > 0:
            logger.warning(f"Reset {result} timeout tasks (threshold: {timeout_seconds}s)")
        return result

    @staticmethod
    def retry_failed_tasks(db: Session, max_retries: Optional[int] = None) -> int:
        """重试失败任务"""
        if max_retries is None:
            max_retries = settings.TASK_MAX_RETRIES

        # 先查询需要重试的任务
        tasks_to_retry = db.query(Task).filter(
            Task.status == TaskStatus.FAILED,
            Task.retry_count < max_retries
        ).with_for_update().all()

        if not tasks_to_retry:
            return 0

        task_nos = [t.task_no for t in tasks_to_retry]
        task_ids = [t.id for t in tasks_to_retry]

        # 重试任务
        db.query(Task).filter(Task.id.in_(task_ids)).update({
            "status": TaskStatus.PENDING,
            "retry_count": Task.retry_count + 1,
            "error_message": None,
        }, synchronize_session=False)

        # 重试关联页面
        if task_nos:
            db.query(Page).filter(
                Page.task_no.in_(task_nos)
            ).update({
                "status": TaskStatus.PENDING,
                "error_message": None,
            }, synchronize_session=False)

        db.commit()
        result = len(tasks_to_retry)
        if result > 0:
            logger.info(f"Retried {result} failed tasks (max_retries: {max_retries})")
        return result

    @staticmethod
    def get_stats(db: Session) -> dict:
        """获取任务统计 - 优化查询，减少数据库往返"""
        from sqlalchemy import func, case

        # 使用单个查询获取所有任务状态统计
        task_stats = db.query(
            func.count(Task.id).label('total'),
            func.count(case((Task.status == TaskStatus.PENDING, 1))).label('pending'),
            func.count(case((Task.status == TaskStatus.ASSIGNED, 1))).label('assigned'),
            func.count(case((Task.status == TaskStatus.RUNNING, 1))).label('running'),
            func.count(case((Task.status == TaskStatus.COMPLETED, 1))).label('completed'),
            func.count(case((Task.status == TaskStatus.FAILED, 1))).label('failed'),
        ).first()

        # 使用单个查询获取所有页面状态统计
        page_stats = db.query(
            func.count(Page.id).label('total'),
            func.count(case((Page.status == TaskStatus.COMPLETED, 1))).label('completed'),
            func.count(case((Page.status == TaskStatus.FAILED, 1))).label('failed'),
        ).first()

        stats = {
            "task_total": task_stats.total,
            "task_pending": task_stats.pending,
            "task_assigned": task_stats.assigned,
            "task_running": task_stats.running,
            "task_completed": task_stats.completed,
            "task_failed": task_stats.failed,
            "page_total": page_stats.total,
            "page_completed": page_stats.completed,
            "page_failed": page_stats.failed,
        }
        logger.debug(f"Stats: {stats}")
        return stats

    @staticmethod
    def get_pages_by_task_no(db: Session, task_no: str) -> List[Page]:
        """获取任务关联的页面列表"""
        return db.query(Page).filter(Page.task_no == task_no).all()

    @staticmethod
    def get_page_by_id(db: Session, page_id: int) -> Optional[Page]:
        """获取页面"""
        return db.query(Page).filter(Page.id == page_id).first()

    @staticmethod
    def get_task_by_id(db: Session, task_id: int) -> Optional[Task]:
        """获取任务"""
        return db.query(Task).filter(Task.id == task_id).first()
