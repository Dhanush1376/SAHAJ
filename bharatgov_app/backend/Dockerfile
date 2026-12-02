# BharatGov Intelligence API
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    USE_TF=0 TRANSFORMERS_NO_TF=1 HF_HOME=/models
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-ocr.txt ./
# CPU-only torch wheel keeps the image smaller
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.11.0 && pip install -r requirements.txt
ARG WITH_OCR=1
RUN if [ "$WITH_OCR" = "1" ]; then pip install -r requirements-ocr.txt; fi
# Pre-download the encoder and NLI models into the image (no runtime downloads)
ARG PRELOAD_MODELS=1
RUN if [ "$PRELOAD_MODELS" = "1" ]; then python -c "from huggingface_hub import snapshot_download as d; d('intfloat/multilingual-e5-small'); d('MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli')"; fi
COPY app ./app
COPY scripts ./scripts
RUN useradd --create-home --uid 10001 bg && mkdir -p /app/data/runtime && chown -R bg /app/data
USER bg
ENV HF_HUB_OFFLINE=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
