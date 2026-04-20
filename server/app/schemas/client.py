from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional
from app.models.client import ClientStatus


class ClientBase(BaseModel):
    """客户端基础字段"""
    name: Optional[str] = Field(None, max_length=100, description="客户端名称")
    region: str = Field(default="Singapore", max_length=50, description="所属区域")
    mac_address: str = Field(..., min_length=1, max_length=17, description="MAC 地址 (唯一标识)")


class ClientCreate(ClientBase):
    """创建客户端请求"""
    pass


class ClientUpdate(BaseModel):
    """更新客户端请求"""
    name: Optional[str] = Field(None, max_length=100)
    region: Optional[str] = Field(None, max_length=50)
    status: Optional[ClientStatus] = None


class ClientHeartbeat(BaseModel):
    """心跳请求"""
    mac_address: str = Field(..., min_length=1, max_length=17, description="MAC 地址")


class ClientResponse(ClientBase):
    """客户端响应"""
    id: int
    status: ClientStatus
    last_heartbeat: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True
