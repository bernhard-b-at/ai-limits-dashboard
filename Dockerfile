FROM python:3.12-slim

WORKDIR /app
COPY *.py languages.json languages.js ./
COPY icons ./icons

ENV AI_LIMITS_BIND=0.0.0.0 \
    AI_LIMITS_PORT=8080 \
    AI_LIMITS_DATA_DIR=/data \
    PYTHONUNBUFFERED=1

VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/summary', timeout=2)" || exit 1

CMD ["python3", "-B", "mac_server.py"]
