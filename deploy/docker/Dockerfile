ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE}

ARG APT_MIRROR=deb.debian.org
ARG PIP_INDEX_URL=https://pypi.org/simple

WORKDIR /app
RUN rm -rf /app/models/nsfw
ENV PYTHONUNBUFFERED=1 \
    SASES_DB_PATH=/data/users.db \
    SASES_DISABLE_LOCAL_EMBEDDING=1 \
    EMBEDDING_MODE=api

COPY requirements.txt .
RUN pip install --no-cache-dir -i ${PIP_INDEX_URL} -r requirements.txt \
    && pip uninstall -y onnxruntime || true

COPY . .
COPY tests /app/tests
RUN mkdir -p data && python scripts/static_manifest.py && cp data/static_manifest.json /app/static_manifest.json
RUN mkdir -p /data

EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/version', timeout=3)" || exit 1

CMD ["python", "-m", "uvicorn", "app_full:app", "--host", "0.0.0.0", "--port", "8001"]
