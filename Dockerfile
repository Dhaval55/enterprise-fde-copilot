# =============================================================================
# Multi-stage Dockerfile for FDE Support & Operations Co-pilot
# Stage 1: Build React frontend
# Stage 2: Run FastAPI backend + serve built frontend
# Ready for GCP Cloud Run / Render
# =============================================================================

# ---- Stage 1: Frontend build ----
FROM node:20-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ .
RUN npm run build

# ---- Stage 2: Backend runtime ----
FROM python:3.11-slim AS backend
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy Python dependencies
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r ./backend/requirements.txt

# Copy backend application
COPY backend/ ./backend/

# Copy built frontend from stage 1
COPY --from=frontend /app/frontend/dist ./backend/frontend/dist

# Environment variables (override at runtime)

ENV GEMINI_CHAT_MODEL=gemini-3.5-flash-lite
ENV GEMINI_EMBED_MODEL=gemini-embedding-001

ENV LANGFUSE_HOST=https://cloud.langfuse.com
ENV FRONTEND_URL="*"
ENV APP_HOST=0.0.0.0
ENV APP_PORT=8080

EXPOSE 8080

CMD ["sh", "-c", "python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]