FROM node:22-slim AS frontend-build

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/user \
    STATIC_DIR=/app/static \
    HOST=0.0.0.0 \
    PORT=7860

RUN apt-get update && apt-get install -y --no-install-recommends \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 user

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user:user backend/app ./app
COPY --chown=user:user backend/data ./data
COPY --from=frontend-build --chown=user:user /frontend/dist ./static

USER user

# Pre-cache ChromaDB's ONNX embedding model so the first RAG call doesn't stall on cold start
RUN python -c "from app.rag import get_knowledge_store; get_knowledge_store()"

EXPOSE 7860

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
