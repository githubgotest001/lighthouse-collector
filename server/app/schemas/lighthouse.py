from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, Any, Dict, List


class CwvMetricsResponse(BaseModel):
    id: int
    report_id: int
    task_id: int
    task_no: str
    client_id: int
    page_id: Optional[int] = None
    performance_score: Optional[int] = None
    fcp: Optional[float] = None
    lcp: Optional[float] = None
    cls: Optional[float] = None
    ttfb: Optional[float] = None
    tbt: Optional[float] = None
    si: Optional[float] = None
    tti: Optional[float] = None
    inp: Optional[float] = None
    created_at: datetime

    class Config:
        from_attributes = True


class RawReportResponse(BaseModel):
    id: int
    task_id: int
    task_no: str
    client_id: int
    page_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class CategoryScoreResponse(BaseModel):
    id: int
    report_id: int
    category: str
    score: Optional[float] = None
    score_int: Optional[int] = None

    class Config:
        from_attributes = True


class AuditResultResponse(BaseModel):
    id: int
    report_id: int
    category: str
    audit_id: str
    title: Optional[str] = None
    score: Optional[float] = None
    numeric_value: Optional[float] = None
    numeric_unit: Optional[str] = None
    audit_type: Optional[str] = None

    class Config:
        from_attributes = True


class OpportunityResponse(BaseModel):
    id: int
    report_id: int
    audit_id: str
    title: Optional[str] = None
    savings_ms: Optional[float] = None
    savings_bytes: Optional[float] = None

    class Config:
        from_attributes = True


class ReportUpload(BaseModel):
    task_id: int = Field(..., ge=1)
    task_no: str = Field(..., min_length=1, max_length=20)
    client_id: int = Field(..., ge=1)
    report: Dict[str, Any]
    page_id: Optional[int] = Field(None, description="关联的页面 ID（多页面采集时必填）")


class ReportUploadResponse(BaseModel):
    report_id: int
    task_no: str
    status: str
