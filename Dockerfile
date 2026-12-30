# =============================================================================
# FDE Support & Operations Co-pilot
# Multi-stage Dockerfile: React + FastAPI
# Deployment: Render / Google Cloud Run
# =============================================================================

# ---- Stage 1: Build React Frontend ----
FROM node:20-alpine AS frontend

WORKDIR /app/frontend

COPY frontend/package.json frontend/package-lock.json ./

RUN npm ci

COPY frontend/ ./

RUN npm run build


# ---- Stage 2: Python Backend Runtime ----
FROM python:3.11-slim AS backend

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Python environment
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/backend

# Install Python dependencies
COPY backend/requirements.txt ./backend/requirements.txt

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r ./backend/requirements.txt

# Copy backend source code
COPY backend/ ./backend/

# Copy React production build
COPY --from=frontend /app/frontend/dist ./backend/frontend/dist

# Application configuration
ENV GEMINI_CHAT_MODEL=gemini-3.5-flash-lite
ENV GEMINI_EMBED_MODEL=gemini-embedding-001

ENV LANGFUSE_HOST=https://cloud.langfuse.com

ENV APP_HOST=0.0.0.0
ENV APP_PORT=8080

EXPOSE 8080

# Start FastAPI application
CMD ["sh", "-c", "python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
