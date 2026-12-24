FROM python:3.12-slim

WORKDIR /app

# Install FFmpeg and runtime libs required for media inspection and assembly
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install bold fonts for Shorts-grade libass captions and drawtext thumbnail covers
RUN apt-get update && apt-get install -y --no-install-recommends \
    fontconfig \
    fonts-dejavu-core \
    fonts-liberation2 \
    && fc-cache -f \
    && rm -rf /var/lib/apt/lists/*

COPY app ./app

ENV PYTHONPATH=/app \
    HF_HUB_DISABLE_XET=1
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
