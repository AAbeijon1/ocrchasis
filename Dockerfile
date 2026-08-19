# Stage 1: Build frontend
FROM node:20-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
# VITE_BASE_PATH: la app en prod queda en un subpath (ej. /ocrchasis/), no en la raíz
ARG VITE_BASE_PATH=/ocrchasis/
RUN VITE_BASE_PATH=$VITE_BASE_PATH npm run build

# Stage 2: Backend runtime
FROM python:3.11-slim

WORKDIR /app

# OpenCV system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 libsm6 libxext6 libxrender1 libgomp1 libzbar0 \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Download model from Google Drive (seeded in image, no host volume needed)
RUN pip install --no-cache-dir gdown==5.2.0
RUN gdown 1CMJQwos3WfMvpc1p24DG_EmHL36Hdx-8 -O model.pt

# Backend code
COPY backend/ .

# Built frontend from stage 1
COPY --from=frontend-build /app/frontend/dist /app/frontend/dist

EXPOSE 8000

# HTTPS opcional: si SSL_CERTFILE/SSL_KEYFILE están definidas, uvicorn sirve TLS
CMD sh -c 'exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}${SSL_CERTFILE:+ --ssl-certfile "$SSL_CERTFILE"}${SSL_KEYFILE:+ --ssl-keyfile "$SSL_KEYFILE"}'
