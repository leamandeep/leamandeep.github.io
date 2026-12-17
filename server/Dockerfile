FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=7860 \
    DATA_DIR=/app/data \
    SAM_CHECKPOINT=/app/weights/sam_vit_b_01ec64.pth \
    SAM_DEVICE=auto \
    MODEL_DEVICE=auto

WORKDIR /app

# libgomp1: OpenMP runtime needed at runtime by torch / cloth-simulation-filter.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libexpat1 libquadmath0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./

# cloth-simulation-filter has no cp313 wheel, so it compiles from source.
# Install g++ just for the build and purge it in the same layer to keep the image small.
# CUDA torch (cu126): on GPU Spaces (T4/L4/…) SAM + chat run on GPU in FP32;
# on CPU-only Spaces torch.cuda.is_available() is False and loaders fall back
# to the CPU INT8 paths automatically (device=auto).
RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ \
    && pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cu126 \
    && pip install --no-cache-dir -r requirements.txt \
    && apt-get purge -y --auto-remove g++ \
    && rm -rf /var/lib/apt/lists/*


COPY app ./app


# Hugging Face Spaces runs containers as uid 1000.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/data /app/weights \
    && chown -R app:app /app

USER app

EXPOSE 7860

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
