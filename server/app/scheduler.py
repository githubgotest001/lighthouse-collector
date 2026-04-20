from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
import logging

from app.database import get_db
from app.services.task_service import TaskService
from app.services.client_service import ClientService

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler()


def reset_timeout_tasks_job():
    """重置超时任务"""
    logger.info("Running scheduled task: reset timeout tasks")
    with get_db() as db:
        count = TaskService.reset_timeout_tasks(db)
        if count > 0:
            logger.info(f"Reset {count} timeout tasks")


def retry_failed_tasks_job():
    """重试失败任务"""
    logger.info("Running scheduled task: retry failed tasks")
    with get_db() as db:
        count = TaskService.retry_failed_tasks(db)
        if count > 0:
            logger.info(f"Retried {count} failed tasks")


def update_offline_clients_job():
    """更新离线客户端状态"""
    logger.info("Running scheduled task: update offline clients")
    with get_db() as db:
        count = ClientService.update_offline_clients(db, timeout_seconds=90)
        if count > 0:
            logger.info(f"Marked {count} clients as offline")


def init_scheduler():
    """初始化定时任务调度器"""
    scheduler.add_job(
        reset_timeout_tasks_job,
        trigger=IntervalTrigger(seconds=60),
        id="reset_timeout_tasks",
        name="Reset timeout tasks",
        replace_existing=True,
    )

    scheduler.add_job(
        retry_failed_tasks_job,
        trigger=IntervalTrigger(minutes=5),
        id="retry_failed_tasks",
        name="Retry failed tasks",
        replace_existing=True,
    )

    scheduler.add_job(
        update_offline_clients_job,
        trigger=IntervalTrigger(seconds=30),
        id="update_offline_clients",
        name="Update offline clients",
        replace_existing=True,
    )

    scheduler.start()
    logger.info("Scheduler started")


def shutdown_scheduler():
    """关闭定时任务调度器"""
    scheduler.shutdown()
    logger.info("Scheduler shutdown")
