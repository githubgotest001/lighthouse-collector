from datetime import datetime
from typing import Optional, List, Dict, Any

from pydantic import BaseModel, Field

from app.models.task import DeviceType, TaskGroupStatus
from app.schemas.page import TaskPageCreateRequest
from app.schemas.task import TaskResponse


class TaskGroupCreate(BaseModel):
    group_name: Optional[str] = Field(None, max_length=200, description="采集组名称")
    repeat_count: int = Field(default=3, ge=1, le=20, description="重复采集次数")
    url: Optional[str] = Field(None, max_length=500, description="默认 URL")
    task_name: Optional[str] = Field(None, max_length=200, description="子任务名称")
    priority: int = Field(default=0, ge=0, le=100, description="优先级")
    device_type: DeviceType = Field(default=DeviceType.DESKTOP, description="设备类型")
    throttling_profile: str = Field(default="SimulatedSlow4G", description="节流配置")
    screen_emulation: Optional[Dict[str, Any]] = Field(None, description="屏幕模拟配置")
    pages: Optional[List[TaskPageCreateRequest]] = Field(
        default=None,
        description="页面列表模板（可省略；省略时每次按 url 自动创建单页面）",
    )


class TaskGroupItemResponse(BaseModel):
    run_seq: int
    task: TaskResponse

    class Config:
        from_attributes = True


class TaskGroupResponse(BaseModel):
    group_no: str
    group_name: Optional[str] = None
    repeat_count: int
    status: TaskGroupStatus
    priority: int
    device_type: DeviceType
    throttling_profile: str
    screen_emulation: Optional[Dict[str, Any]] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    items: Optional[List[TaskGroupItemResponse]] = None

    class Config:
        from_attributes = True


class TaskGroupListResponse(BaseModel):
    total: int
    items: List[TaskGroupResponse]
