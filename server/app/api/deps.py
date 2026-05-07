from fastapi import Depends, HTTPException, Header
from typing import Optional
from sqlalchemy.orm import Session

from app.database import get_db, get_cms_db
from app.models.client import Client
from app.config import get_settings

settings = get_settings()


def get_db_session():
    """获取数据库会话"""
    with get_db() as db:
        yield db


def get_cms_db_session():
    """获取 CMS 数据源会话"""
    with get_cms_db() as db:
        yield db


def verify_api_key(x_api_key: Optional[str] = Header(None)) -> str:
    """验证 API 密钥"""
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing API key")
    if x_api_key != settings.API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return x_api_key


def get_client_or_404(db: Session, client_id: str) -> Client:
    """获取客户端或抛出 404"""
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail=f"Client {client_id} not found")
    return client
