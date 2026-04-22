from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """应用配置"""

    # 应用配置
    APP_NAME: str = "Lighthouse Collector API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # MySQL 配置（本地默认，线上通过环境变量覆盖）
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "auto_test"

    @property
    def DB_URL(self) -> str:
        return f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    # 任务配置
    TASK_LOCK_TIMEOUT: int = 300  # 任务锁定超时时间（秒）
    TASK_MAX_RETRIES: int = 3  # 任务最大重试次数
    HEARTBEAT_INTERVAL: int = 30  # 心跳间隔（秒）

    # 日志配置
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "logs/app.log"

    # API 密钥（用于简单的客户端认证）
    API_KEY: str = "your-secret-api-key-change-in-production"

    # 反向代理路径（如部署在 /lhr-coll-server 下则设为 /lhr-coll-server）
    ROOT_PATH: str = ""

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()
