from datetime import date, datetime
from typing import List, Optional, Tuple

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.task import Task, TaskGroup, TaskGroupItem, TaskStatus, TaskGroupStatus, DeviceType
from app.services.task_service import TaskService


class TaskGroupService:
    @staticmethod
    def generate_group_no(db: Session) -> str:
        today = date.today()
        date_str = today.strftime("%Y%m%d")
        result = db.execute(
            text(
                """
                SELECT group_no FROM lhr_task_group
                WHERE group_no LIKE :prefix
                ORDER BY group_no DESC
                LIMIT 1
                """
            ),
            {"prefix": f"G{date_str}%"},
        ).fetchone()

        if result:
            seq = int(result[0][-3:]) + 1
        else:
            seq = 1
        return f"G{date_str}{seq:03d}"

    @staticmethod
    def create_group_and_tasks(
        db: Session,
        group_name: Optional[str],
        repeat_count: int,
        default_url: str,
        task_name: Optional[str],
        priority: int,
        device_type: DeviceType,
        throttling_profile: str,
        screen_emulation: Optional[dict],
        pages_data: Optional[List[dict]],
    ) -> Tuple[TaskGroup, List[TaskGroupItem]]:
        group = TaskGroup(
            group_no=TaskGroupService.generate_group_no(db),
            group_name=group_name,
            repeat_count=repeat_count,
            status=TaskGroupStatus.PENDING,
            priority=priority,
            device_type=device_type,
            throttling_profile=throttling_profile,
            screen_emulation=screen_emulation,
        )
        db.add(group)
        db.commit()
        db.refresh(group)

        items: List[TaskGroupItem] = []
        for run_seq in range(1, repeat_count + 1):
            sub_task_name = task_name
            if task_name:
                sub_task_name = f"{task_name} #{run_seq}"
            task, _ = TaskService.create_task(
                db=db,
                default_url=default_url,
                task_name=sub_task_name,
                priority=priority,
                device_type=device_type,
                throttling_profile=throttling_profile,
                screen_emulation=screen_emulation,
                pages_data=pages_data,
            )
            task.group_no = group.group_no
            item = TaskGroupItem(
                group_no=group.group_no,
                task_id=task.id,
                task_no=task.task_no,
                run_seq=run_seq,
            )
            db.add(item)
            db.commit()
            db.refresh(item)
            items.append(item)

        return group, items

    @staticmethod
    def list_groups(db: Session, skip: int = 0, limit: int = 50) -> Tuple[int, List[TaskGroup]]:
        query = db.query(TaskGroup)
        total = query.count()
        groups = query.order_by(TaskGroup.created_at.desc()).offset(skip).limit(limit).all()
        return total, groups

    @staticmethod
    def get_group_by_no(db: Session, group_no: str) -> Optional[TaskGroup]:
        group = db.query(TaskGroup).filter(TaskGroup.group_no == group_no).first()
        if not group:
            return None

        TaskGroupService.refresh_group_status(db, group)
        return group

    @staticmethod
    def get_group_items_with_tasks(db: Session, group_no: str) -> List[Tuple[TaskGroupItem, Task]]:
        if not group_no:
            return []
        return (
            db.query(TaskGroupItem, Task)
            .join(Task, TaskGroupItem.task_id == Task.id)
            .filter(TaskGroupItem.group_no == group_no)
            .order_by(TaskGroupItem.run_seq.asc())
            .all()
        )

    @staticmethod
    def refresh_group_status(db: Session, group: TaskGroup) -> TaskGroupStatus:
        tasks = db.query(Task.status).filter(Task.group_no == group.group_no).all()
        statuses = [t[0] for t in tasks]

        if not statuses:
            new_status = TaskGroupStatus.PENDING
        elif all(s == TaskStatus.COMPLETED for s in statuses):
            new_status = TaskGroupStatus.COMPLETED
        elif any(s == TaskStatus.RUNNING for s in statuses):
            new_status = TaskGroupStatus.RUNNING
        elif any(s == TaskStatus.FAILED for s in statuses):
            new_status = TaskGroupStatus.FAILED
        else:
            new_status = TaskGroupStatus.PENDING

        if new_status != group.status:
            group.status = new_status
            if new_status == TaskGroupStatus.COMPLETED:
                group.completed_at = datetime.utcnow()
            db.commit()
            db.refresh(group)
        return new_status

    @staticmethod
    def refresh_group_status_by_task(db: Session, task: Task) -> None:
        if not task or not task.group_no:
            return
        group = db.query(TaskGroup).filter(TaskGroup.group_no == task.group_no).first()
        if not group:
            return
        TaskGroupService.refresh_group_status(db, group)
