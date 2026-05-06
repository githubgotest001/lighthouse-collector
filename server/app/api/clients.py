from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List
import logging

from app.api.deps import get_db_session
from app.models.client import Client, ClientStatus
from app.schemas.client import ClientCreate, ClientResponse, ClientUpdate, ClientHeartbeat
from app.services.client_service import ClientService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/register",
    response_model=ClientResponse,
    status_code=status.HTTP_201_CREATED,
    summary="注册客户端",
    description="注册或更新采集客户端，以 MAC 地址为唯一标识。MAC 已存在则更新为 ONLINE 并刷新心跳，新 MAC 则创建记录。",
)
def register_client(client_data: ClientCreate, db: Session = Depends(get_db_session)):
    client, is_new = ClientService.register(db, client_data)
    if is_new:
        logger.info(f"New client registered: mac={client.mac_address}, id={client.id}")
    else:
        logger.info(f"Client re-registered: mac={client.mac_address}, id={client.id}")
    return client


@router.post(
    "/heartbeat",
    response_model=ClientResponse,
    summary="客户端心跳",
    description="接收客户端心跳上报，刷新最后心跳时间。若客户端不存在则返回 404。",
)
def heartbeat(heartbeat_data: ClientHeartbeat, db: Session = Depends(get_db_session)):
    client = ClientService.heartbeat(db, heartbeat_data.mac_address)
    if not client:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Client with MAC '{heartbeat_data.mac_address}' not found"
        )
    return client


@router.post(
    "/update",
    response_model=ClientResponse,
    summary="更新客户端信息",
    description="根据 MAC 地址更新客户端的名称、区域或状态信息。",
)
def update_client(
    mac_address: str,
    update_data: ClientUpdate,
    db: Session = Depends(get_db_session)
):
    client = ClientService.get_by_mac(db, mac_address)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    if update_data.name is not None:
        client.name = update_data.name
    if update_data.region is not None:
        client.region = update_data.region
    if update_data.status is not None:
        client.status = update_data.status

    try:
        db.commit()
        db.refresh(client)
        logger.info(f"Client updated: {client.id} (mac={mac_address})")
        return client
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Client MAC address already exists")


@router.get(
    "/list",
    response_model=List[ClientResponse],
    summary="客户端列表",
    description="获取客户端列表，支持按在线状态筛选，支持分页。",
)
def list_clients(
    skip: int = 0,
    limit: int = 100,
    status_filter: ClientStatus = None,
    db: Session = Depends(get_db_session)
):
    query = db.query(Client)
    if status_filter:
        query = query.filter(Client.status == status_filter)
    clients = query.offset(skip).limit(limit).all()
    logger.debug(f"Listed {len(clients)} clients (status_filter: {status_filter})")
    return clients


@router.get(
    "/{client_id}",
    response_model=ClientResponse,
    summary="客户端详情",
    description="根据客户端数字 ID 获取客户端详情信息。",
)
def get_client(client_id: int, db: Session = Depends(get_db_session)):
    client = ClientService.get_by_id(db, client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    return client
