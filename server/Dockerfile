FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=7860 \
    DATA_DIR=/app/data \
    SAM_CHECKPOINT=/app/weights/sam_vit_b_01ec64.pth

WORKDIR /app

# libgomp1: OpenMP runtime needed by torch / cloth-simulation-filter.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# CPU-only torch BEFORE requirements.txt: the glibc (manylinux) wheels on
# python:3.12-slim support this; the old python:3.12-alpine (musl) base did not.
COPY requirements.txt ./
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Hugging Face Spaces runs containers as uid 1000.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/data /app/weights \
    && chown -R app:app /app

USER app

EXPOSE 7860

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
