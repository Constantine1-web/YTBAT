FROM python:3.12-slim

WORKDIR /app

# Single combined system layer: FFmpeg, libpq, health curl, and bold caption/cover fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libpq5 \
    curl \
    fontconfig \
    fonts-dejavu-core \
    fonts-liberation2 \
    && fc-cache -f \
    && rm -rf /var/lib/apt/lists/*

# Install runtime dependencies only (pytest lives in requirements-dev.txt)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Bake both application code and read-only ops scripts (check_schema_parity.py)
COPY app ./app
COPY scripts ./scripts

ENV PYTHONPATH=/app \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_DISABLE_XET=1

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
