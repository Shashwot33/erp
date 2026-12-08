FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/backend
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-noto-core libpango-1.0-0 libpangoft2-1.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements*.txt backend/
RUN --mount=type=cache,target=/root/.cache/pip pip install -r backend/requirements-dev.txt
COPY pyproject.toml ./
COPY backend/ backend/
EXPOSE 8000
