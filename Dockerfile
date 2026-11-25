# Hosted demo image (see docs/hosted-demo.md). Base requirements only: no pyannote or torch,
# so speakers are identified from the conversation (app/speaker_fallback.py).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements-lock.txt .
RUN pip install -r requirements-lock.txt
COPY app ./app
COPY static ./static
ENV APP_MODE=live DATA_DIR=/data AUDIO_PIPELINE=local_huit
EXPOSE 8080
# One worker only: the session files and audio queue use in-process locks.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*"]
