FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && python -c "import pymysql"

COPY . ./

EXPOSE 8080

# 每次容器启动先初始化演示知识库，再启动 FastAPI。
CMD ["sh", "-c", "python seed_knowledge.py && exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
