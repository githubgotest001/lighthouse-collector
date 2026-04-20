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


@router.post("/register", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
def register_client(client_data: ClientCreate, db: Session = Depends(get_db_session)):
    """注册或更新客户端 (以 mac_address 为唯一标识)"""
    client, is_new = ClientService.register(db, client_data)
    if is_new:
        logger.info(f"New client registered: mac={client.mac_address}, id={client.id}")
    else:
        logger.info(f"Client re-registered: mac={client.mac_address}, id={client.id}")
    return client


@router.post("/heartbeat", response_model=ClientResponse)
def heartbeat(heartbeat_data: ClientHeartbeat, db: Session = Depends(get_db_session)):
    """接收客户端心跳"""
    client = ClientService.heartbeat(db, heartbeat_data.mac_address)
    if not client:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Client with MAC '{heartbeat_data.mac_address}' not found"
        )
    return client


@router.get("/{client_id}", response_model=ClientResponse)
def get_client(client_id: int, db: Session = Depends(get_db_session)):
    """获取客户端详情"""
    client = ClientService.get_by_id(db, client_id)
    if not client:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Client {client_id} not found"
        )
    return client


@router.get("/mac/{mac_address}", response_model=ClientResponse)
def get_client_by_mac(mac_address: str, db: Session = Depends(get_db_session)):
    """通过 MAC 地址获取客户端"""
    client = ClientService.get_by_mac(db, mac_address)
    if not client:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Client with MAC '{mac_address}' not found"
        )
    return client


@router.put("/{client_id}", response_model=ClientResponse)
def update_client(
    client_id: int,
    update_data: ClientUpdate,
    db: Session = Depends(get_db_session)
):
    """更新客户端信息"""
    client = ClientService.get_by_id(db, client_id)
    if not client:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Client {client_id} not found"
        )

    if update_data.name is not None:
        client.name = update_data.name
    if update_data.region is not None:
        client.region = update_data.region
    if update_data.status is not None:
        client.status = update_data.status

    try:
        db.commit()
        db.refresh(client)
        logger.info(f"Client updated: {client_id}")
        return client
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Client MAC address already exists"
        )


@router.get("/", response_model=List[ClientResponse])
def list_clients(
    skip: int = 0,
    limit: int = 100,
    status_filter: ClientStatus = None,
    db: Session = Depends(get_db_session)
):
    """获取客户端列表"""
    query = db.query(Client)
    if status_filter:
        query = query.filter(Client.status == status_filter)
    clients = query.offset(skip).limit(limit).all()
    logger.debug(f"Listed {len(clients)} clients (status_filter: {status_filter})")
    return clients
