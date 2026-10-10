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

# 先建表；仅在 DEMO_MODE=true 时写入虚构演示数据，成功后再启动服务。
CMD ["sh", "-c", "python startup_init.py && exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
