from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, List, Dict, Any
from app.models.task import TaskStatus, DeviceType
from app.schemas.page import TaskPageCreateRequest


class TaskCreate(BaseModel):
    url: Optional[str] = Field(None, max_length=500, description="页面 URL（作为 Page 的默认 URL）")
    task_name: Optional[str] = Field(None, max_length=200, description="任务名称")
    priority: int = Field(default=0, ge=0, le=100, description="优先级")
    device_type: DeviceType = Field(default=DeviceType.DESKTOP, description="设备类型")
    throttling_profile: str = Field(default="SimulatedSlow4G", description="节流配置")
    screen_emulation: Optional[Dict[str, Any]] = Field(None, description="屏幕模拟配置")
    pages: Optional[List[TaskPageCreateRequest]] = Field(
        default=None,
        description="页面列表（可省略；省略时自动基于 url 字段创建单条页面记录）"
    )


class TaskBatchCreate(BaseModel):
    urls: List[str] = Field(..., min_length=1, max_length=100, description="URL 列表（每个 URL 创建一个任务）")
    task_names: Optional[List[str]] = Field(None, max_length=100, description="任务名称列表（可选，每个 URL 对应一个名称）")
    priority: int = Field(default=0, ge=0, le=100, description="优先级")
    device_type: DeviceType = Field(default=DeviceType.DESKTOP, description="设备类型")
    throttling_profile: str = Field(default="SimulatedSlow4G", description="节流配置")
    screen_emulation: Optional[Dict[str, Any]] = Field(None, description="屏幕模拟配置")
    pages: Optional[List[TaskPageCreateRequest]] = Field(
        default=None,
        description="页面列表模板（可省略；省略时每个任务自动基于对应 URL 创建单条页面记录）"
    )


class TaskUpdate(BaseModel):
    status: Optional[TaskStatus] = None
    error_message: Optional[str] = None


class TaskClaim(BaseModel):
    client_id: int = Field(..., ge=1, description="客户端 ID")
    count: int = Field(default=1, ge=1, le=10)


class TaskResponse(BaseModel):
    id: int
    task_no: str
    task_name: Optional[str] = None
    device_type: DeviceType
    throttling_profile: str
    screen_emulation: Optional[Dict[str, Any]] = None
    status: TaskStatus
    client_id: Optional[int] = None
    priority: int
    retry_count: int
    max_retries: int
    error_message: Optional[str] = None
    created_at: datetime
    locked_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class TaskListResponse(BaseModel):
    total: int
    items: List[TaskResponse]


class CmsSiteLinkItem(BaseModel):
    id: int
    region_id: int
    language_id: int
    url: str
    path: str
    slug: str
    url_position: str
    gen_type: str


class CmsSiteLinkListResponse(BaseModel):
    total: int
    items: List[CmsSiteLinkItem]
