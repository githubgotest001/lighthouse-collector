from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from datetime import datetime, timedelta
from typing import List, Optional, Tuple
import logging

from app.models.client import Client, ClientStatus
from app.schemas.client import ClientCreate, ClientUpdate

logger = logging.getLogger(__name__)


class ClientService:
    """客户端服务"""

    @staticmethod
    def register(db: Session, client_data: ClientCreate) -> Tuple[Client, bool]:
        """
        注册或更新客户端 (以 mac_address 为唯一标识)
        返回: (client, is_new) - 客户端对象和是否是新注册
        """
        logger.info(f"Registering client: mac={client_data.mac_address}, name={client_data.name}")

        # 查找已存在的客户端 (以 mac_address 为唯一标识)
        existing = db.query(Client).filter(Client.mac_address == client_data.mac_address).first()

        if existing:
            # 更新现有客户端
            existing.status = ClientStatus.ONLINE
            existing.last_heartbeat = datetime.utcnow()
            if client_data.name:
                existing.name = client_data.name
            if client_data.region:
                existing.region = client_data.region
            db.commit()
            db.refresh(existing)
            logger.info(f"Client re-registered: mac={client_data.mac_address}, id={existing.id}")
            return existing, False

        # 创建新客户端
        client = Client(
            name=client_data.name,
            region=client_data.region,
            mac_address=client_data.mac_address,
            status=ClientStatus.ONLINE,
            last_heartbeat=datetime.utcnow(),
        )
        db.add(client)

        try:
            db.commit()
            db.refresh(client)
            logger.info(f"New client registered: mac={client.mac_address}, id={client.id}")
            return client, True
        except IntegrityError:
            db.rollback()
            # 如果 mac_address 冲突，回退到查询
            existing = db.query(Client).filter(Client.mac_address == client_data.mac_address).first()
            if existing:
                existing.status = ClientStatus.ONLINE
                existing.last_heartbeat = datetime.utcnow()
                db.commit()
                db.refresh(existing)
                return existing, False
            raise

    @staticmethod
    def heartbeat(db: Session, mac_address: str) -> Optional[Client]:
        """更新心跳"""
        client = db.query(Client).filter(Client.mac_address == mac_address).first()
        if client:
            client.status = ClientStatus.ONLINE
            client.last_heartbeat = datetime.utcnow()
            db.commit()
            db.refresh(client)
            logger.debug(f"Client heartbeat updated: mac={mac_address}")
        else:
            logger.warning(f"Heartbeat received for unknown client: mac={mac_address}")
        return client

    @staticmethod
    def get_by_id(db: Session, client_id: int) -> Optional[Client]:
        """获取客户端"""
        return db.query(Client).filter(Client.id == client_id).first()

    @staticmethod
    def get_by_mac(db: Session, mac_address: str) -> Optional[Client]:
        """通过 MAC 地址获取客户端"""
        return db.query(Client).filter(Client.mac_address == mac_address).first()

    @staticmethod
    def list_online(db: Session) -> List[Client]:
        """获取在线客户端列表"""
        return db.query(Client).filter(Client.status == ClientStatus.ONLINE).all()

    @staticmethod
    def update_offline_clients(db: Session, timeout_seconds: int = 90) -> int:
        """标记超时不在线的客户端"""
        threshold = datetime.utcnow() - timedelta(seconds=timeout_seconds)
        result = db.query(Client).filter(
            Client.status == ClientStatus.ONLINE,
            Client.last_heartbeat < threshold
        ).update({"status": ClientStatus.OFFLINE})
        db.commit()
        if result > 0:
            logger.warning(f"Marked {result} clients as offline (threshold: {timeout_seconds}s)")
        return result
