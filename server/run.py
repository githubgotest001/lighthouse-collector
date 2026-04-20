"""
Lighthouse Collector API 启动脚本

环境变量配置:
    HOST: 监听地址 (默认: 0.0.0.0)
    PORT: 监听端口 (默认: 8000)
    RELOAD: 是否启用热重载 (默认: false，生产环境设为 false)
    WORKERS: 工作进程数 (默认: 1，Linux 下可设为 CPU 核心数)
    LOG_LEVEL: 日志级别 (默认: info)
"""
import os
import uvicorn
from app.main import app

# 从环境变量读取配置，支持 Docker/K8s 部署
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
RELOAD = os.getenv("RELOAD", "false").lower() == "true"
WORKERS = int(os.getenv("WORKERS", "1"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "info")


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=HOST,
        port=PORT,
        reload=RELOAD,
        workers=WORKERS if not RELOAD else 1,
        log_level=LOG_LEVEL,
    )
