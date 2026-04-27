from sqlalchemy import Column, BigInteger, String, DateTime, Enum as SQLEnum, Integer
from datetime import datetime
import enum

from app.database import Base


class ClientStatus(str, enum.Enum):
    ONLINE = "online"
    OFFLINE = "offline"


class Client(Base):
    __tablename__ = "lhr_client"
    __table_args__ = (
        {'comment': '采集客户端/节点注册信息'},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True, comment='自增主键')
    name = Column(String(100), nullable=True, index=True, comment='客户端名称')
    mac_address = Column(String(17), unique=True, nullable=True, index=True, comment='MAC 地址 (唯一标识)')
    region = Column(String(50), default="Singapore", comment='所属区域')
    status = Column(SQLEnum(ClientStatus), default=ClientStatus.OFFLINE, comment='在线状态: online/offline')
    last_heartbeat = Column(DateTime, nullable=True, comment='最后心跳时间')
    created_at = Column(DateTime, default=datetime.utcnow, comment='注册时间')

    def __repr__(self):
        return f"<Client(id={self.id}, mac={self.mac_address}, status={self.status})>"
