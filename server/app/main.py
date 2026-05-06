from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import gzip
import json
import logging
import os
import time

from app.config import get_settings
from app.database import init_db
from app.api import clients, tasks, pages, reports, analytics
from app.scheduler import init_scheduler, shutdown_scheduler

settings = get_settings()

# 配置日志
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(settings.LOG_FILE),
    ],
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    logger.info("Starting Lighthouse Collector API...")

    # 打印配置信息，方便排查环境变量是否生效
    logger.info(f"[Config] APP_NAME: {settings.APP_NAME}")
    logger.info(f"[Config] APP_VERSION: {settings.APP_VERSION}")
    logger.info(f"[Config] ROOT_PATH: '{settings.ROOT_PATH}'")
    logger.info(f"[Config] DB_HOST: {settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}")
    logger.info(f"[Config] LOG_LEVEL: {settings.LOG_LEVEL}")
    logger.info(f"[Config] API requests should hit: {settings.ROOT_PATH}/api/tasks (or other endpoints)")

    init_db()
    logger.info("Database initialized.")
    init_scheduler()
    logger.info("Scheduler started.")
    yield
    shutdown_scheduler()
    logger.info("Shutting down Lighthouse Collector API...")


app = FastAPI(
    title="Lighthouse Collector API",
    version=settings.APP_VERSION,
    description="分布式 Lighthouse 网页性能采集系统 API\n\n"
                "## 模块说明\n"
                "- **客户端管理**：采集节点注册、心跳、信息更新\n"
                "- **任务管理**：采集任务的创建、抢占、状态更新\n"
                "- **页面管理**：采集页面详情与状态更新\n"
                "- **报告管理**：Lighthouse 报告上传与自动解析\n"
                "- **数据分析**：统计摘要、趋势、审计通过率、页面聚合、对比分析\n",
    root_path=settings.ROOT_PATH,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """记录所有入站请求路径，包含耗时和状态码"""
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time

    logger.info(
        f"[Request] {request.method} {request.url.path} | root_path: '{request.app.root_path}' | "
        f"status: {response.status_code} | duration: {round(duration * 1000, 2)}ms | "
        f"user_agent: {request.headers.get('user-agent', 'unknown')}"
    )
    return response


@app.middleware("http")
async def gzip_middleware(request: Request, call_next):
    """自动解压 Gzip 请求体"""
    if request.headers.get("Content-Encoding") == "gzip":
        body = await request.body()
        try:
            decompressed = gzip.decompress(body)
            json_data = json.loads(decompressed)
            request._json = json_data
        except Exception:
            pass
    return await call_next(request)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理"""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error": str(exc)},
    )


app.include_router(clients.router, prefix="/api/clients", tags=["客户端管理"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["任务管理"])
app.include_router(pages.router, prefix="/api/pages", tags=["页面管理"])
app.include_router(reports.router, prefix="/api/reports", tags=["报告管理"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["数据分析"])


@app.get("/", summary="服务信息", description="返回服务名称、版本号和运行状态。")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
    }


@app.get("/health", summary="健康检查", description="服务健康检查端点，返回 healthy 状态。")
async def health_check():
    return {"status": "healthy"}
