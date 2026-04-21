# ============================================================
# Lighthouse Collector API - Docker 部署文件
# ============================================================
# 基础镜像：Python 3.11 slim 版本
FROM python:3.11-slim

# 防止 Python 生成 .pyc 文件和缓冲问题
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# 设置工作目录
WORKDIR /app

# ----------------------------------------
# 第一阶段：安装依赖
# ----------------------------------------
# 先复制依赖文件以利用 Docker 缓存层
COPY requirements.txt .

# 安装依赖：
# - pymysql: MySQL 数据库驱动
# - cryptography: 密码学库（pymysql 需要）
# - pydantic-settings: 配置管理
# - fastapi: Web 框架
# - uvicorn: ASGI 服务器
# - sqlalchemy: ORM
# - apscheduler: 定时任务调度
RUN pip install --no-cache-dir -r requirements.txt

# ----------------------------------------
# 第二阶段：复制应用代码
# ----------------------------------------
COPY app/ ./app/
COPY run.py ./

# 创建日志目录（容器内）
RUN mkdir -p /app/logs

# ----------------------------------------
# 健康检查
# ----------------------------------------
# 容器健康检查：每 30 秒检查一次 /health 端点
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# ----------------------------------------
# 暴露端口
# ----------------------------------------
EXPOSE 8000

# ----------------------------------------
# 启动命令
# ----------------------------------------
# 支持以下环境变量配置（生产环境必填，本地开发可省略使用 .env 文件）：
#   HOST: 监听地址 (默认: 0.0.0.0)
#   PORT: 监听端口 (默认: 8000)
#   RELOAD: 热重载 (默认: false，生产环境必须为 false)
#   WORKERS: 工作进程数 (默认: 1)
#   LOG_LEVEL: 日志级别 (默认: info)
#   DB_HOST: 数据库地址 (本地默认 localhost，线上必填)
#   DB_PORT: 数据库端口 (默认: 3306)
#   DB_USER: 数据库用户名 (本地默认 root，线上必填)
#   DB_PASSWORD: 数据库密码 (本地默认空，线上必填)
#   DB_NAME: 数据库名 (本地默认 auto_test，线上必填)
#   API_KEY: API 密钥 (生产必改)
#
# 示例：
#   docker run -d -p 8000:8000 \
#     -e DB_HOST=mysql.example.com \
#     -e DB_USER=root \
#     -e DB_PASSWORD=secret \
#     -e DB_NAME=lighthouse \
#     -e API_KEY=my-secret-key \
#     lighthouse-collector-api
CMD ["python", "run.py"]
