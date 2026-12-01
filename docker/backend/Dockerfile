FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FOOD_DELIVERY_DATA_DIR=/srv/data

WORKDIR /srv/app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts ./scripts
# FastAPI mounts these files at startup.
COPY frontend ./frontend
COPY data /srv/data

RUN groupadd --gid 10001 bytebites \
    && useradd --uid 10001 --gid bytebites --no-create-home bytebites \
    && chown -R bytebites:bytebites /srv/data

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).close()"]

# Sessions and storage locks live in the application process.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
