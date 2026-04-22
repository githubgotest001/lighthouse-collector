# Lighthouse Collector API
FROM reg-sg-hw.haier.net/library/python:3.11-slim

# 禁止 Python 生成 .pyc 和缓冲
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# 利用 Docker 缓存层，先复制依赖文件再安装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制应用代码
COPY app/ ./app/
COPY run.py ./
RUN mkdir -p logs

EXPOSE 8000

# 支持环境变量：DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, API_KEY, LOG_LEVEL, HOST, PORT, RELOAD, WORKERS, ROOT_PATH
# 示例：docker run -d -p 8000:8000 -e ROOT_PATH=/lhr-coll-server -e DB_HOST=mysql -e DB_USER=root -e DB_PASSWORD=secret -e DB_NAME=auto_test -e API_KEY=xxx api
CMD ["python", "run.py"]
