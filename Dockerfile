FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NEXORA_DB_PATH=/data/nexora.db
WORKDIR /app
COPY app.py /app/
COPY static/ /app/static/
RUN useradd --uid 10001 --create-home nexora && mkdir -p /data && chown nexora:nexora /data
USER nexora
VOLUME ["/data"]
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s CMD python -c "from urllib.request import urlopen;urlopen('http://127.0.0.1:8765/api/health',timeout=2)"
CMD ["python","app.py","--host","0.0.0.0","--port","8765"]
