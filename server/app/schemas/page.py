from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, Dict, Any, List
from app.models.task import TaskStatus, DeviceType


class PageBase(BaseModel):
    """页面基础字段"""
    url: str = Field(..., min_length=1, max_length=500, description="页面 URL")
    page_name: Optional[str] = Field(None, max_length=200, description="页面名称")
    page_path: Optional[str] = Field(None, max_length=200, description="页面路径")


class PageCreate(PageBase):
    """创建页面请求"""
    device_type: Optional[DeviceType] = Field(None, description="设备类型（继承自任务或单独设置）")
    lighthouse_config: Optional[Dict[str, Any]] = Field(None, description="自定义 Lighthouse 配置")


class TaskPageCreateRequest(BaseModel):
    """任务内嵌页面请求（供 TaskCreate / TaskBatchCreate 使用）"""
    url: Optional[str] = Field(None, description="页面 URL（可省略，默认继承任务 URL）")
    page_name: Optional[str] = Field(None, max_length=200, description="页面名称")
    page_path: Optional[str] = Field(None, max_length=200, description="页面路径")
    device_type: Optional[DeviceType] = Field(None, description="设备类型（可省略，继承自任务）")
    lighthouse_config: Optional[Dict[str, Any]] = Field(None, description="自定义 Lighthouse 配置")


class PageUpdate(BaseModel):
    """更新页面请求"""
    status: Optional[TaskStatus] = None
    error_message: Optional[str] = None
    report_id: Optional[int] = None


class PageResponse(PageBase):
    """页面响应"""
    id: int
    task_no: str
    status: TaskStatus
    client_id: Optional[int] = None
    device_type: Optional[DeviceType] = None
    lighthouse_config: Optional[Dict[str, Any]] = None
    report_id: Optional[int] = None
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True
