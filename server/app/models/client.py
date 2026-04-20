from sqlalchemy import Column, BigInteger, String, DateTime, Enum as SQLEnum, Integer
from datetime import datetime
import enum

from app.database import Base


class ClientStatus(str, enum.Enum):
    """客户端状态枚举"""
    ONLINE = "online"    # 在线
    OFFLINE = "offline"  # 离线


class Client(Base):
    """客户端/采集节点模型"""
    __tablename__ = "lhr_client"

    id = Column(BigInteger, primary_key=True, autoincrement=True)  # 自增主键
    name = Column(String(100), nullable=True, index=True)  # 客户端名称
    mac_address = Column(String(17), unique=True, nullable=True, index=True)  # MAC 地址 (唯一标识)
    region = Column(String(50), default="Singapore")  # 所属区域
    status = Column(SQLEnum(ClientStatus), default=ClientStatus.OFFLINE)  # 在线状态
    last_heartbeat = Column(DateTime, nullable=True)  # 最后心跳时间
    created_at = Column(DateTime, default=datetime.utcnow)  # 注册时间

    def __repr__(self):
        return f"<Client(id={self.id}, mac={self.mac_address}, status={self.status})>"
