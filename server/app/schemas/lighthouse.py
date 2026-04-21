from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, Any, Dict


class LighthouseMetrics(BaseModel):
    """Lighthouse 性能指标"""
    performance_score: Optional[int] = None
    fcp: Optional[float] = None
    lcp: Optional[float] = None
    cls: Optional[float] = None
    ttfb: Optional[float] = None
    fid: Optional[float] = None
    tbt: Optional[float] = None
    si: Optional[float] = None
    fci: Optional[float] = None
    tti: Optional[float] = None


class LighthouseReportCreate(BaseModel):
    """创建 Lighthouse 报告"""
    task_id: int = Field(..., ge=1)
    task_no: str = Field(..., min_length=1, max_length=20)
    client_id: int = Field(..., ge=1)
    raw_report: Dict[str, Any]
    metrics: LighthouseMetrics


class ReportUpload(BaseModel):
    """报告上传"""
    task_id: int = Field(..., ge=1)
    task_no: str = Field(..., min_length=1, max_length=20)
    client_id: int = Field(..., ge=1)
    report: Dict[str, Any]
    page_id: Optional[int] = Field(None, description="关联的页面 ID（多页面采集时必填）")


class LighthouseReportResponse(BaseModel):
    """Lighthouse 报告响应"""
    id: int
    task_id: int
    task_no: str
    client_id: int
    raw_report: Dict[str, Any]
    performance_score: Optional[int] = None
    fcp: Optional[float] = None
    lcp: Optional[float] = None
    cls: Optional[float] = None
    ttfb: Optional[float] = None
    fid: Optional[float] = None
    tbt: Optional[float] = None
    si: Optional[float] = None
    fci: Optional[float] = None
    tti: Optional[float] = None
    created_at: datetime

    class Config:
        from_attributes = True
