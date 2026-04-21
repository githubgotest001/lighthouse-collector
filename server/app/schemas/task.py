from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, List, Dict, Any
from app.models.task import TaskStatus, DeviceType
from app.schemas.page import TaskPageCreateRequest


class TaskBase(BaseModel):
    """任务基础字段"""
    url: str = Field(..., min_length=1, max_length=500, description="采集目标 URL")


class TaskCreate(TaskBase):
    """创建任务请求"""
    priority: int = Field(default=0, ge=0, le=100, description="优先级")
    device_type: DeviceType = Field(default=DeviceType.DESKTOP, description="设备类型")
    throttling_profile: str = Field(default="SimulatedSlow4G", description="节流配置")
    screen_emulation: Optional[Dict[str, Any]] = Field(None, description="屏幕模拟配置")
    pages: Optional[List[TaskPageCreateRequest]] = Field(
        default=None,
        description="页面列表（可省略；省略时自动基于任务 URL 创建单条页面记录）"
    )


class TaskBatchCreate(BaseModel):
    """批量创建任务请求"""
    urls: List[str] = Field(..., min_length=1, max_length=100, description="URL 列表")
    priority: int = Field(default=0, ge=0, le=100, description="优先级")
    device_type: DeviceType = Field(default=DeviceType.DESKTOP, description="设备类型")
    throttling_profile: str = Field(default="SimulatedSlow4G", description="节流配置")
    screen_emulation: Optional[Dict[str, Any]] = Field(None, description="屏幕模拟配置")
    pages: Optional[List[TaskPageCreateRequest]] = Field(
        default=None,
        description="页面列表（可省略；省略时自动基于各任务 URL 创建单条页面记录）"
    )


class TaskUpdate(BaseModel):
    """更新任务请求"""
    status: Optional[TaskStatus] = None
    error_message: Optional[str] = None


class TaskClaim(BaseModel):
    """抢占任务请求"""
    client_id: int = Field(..., ge=1, description="客户端 ID")
    count: int = Field(default=1, ge=1, le=10)


class TaskResponse(TaskBase):
    """任务响应"""
    id: int
    task_no: str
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
    """任务列表响应"""
    total: int
    items: List[TaskResponse]
