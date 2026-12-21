# AI assistance: written by Sander Sirge with Claude Code (Anthropic, Nov 2026), then reviewed and
# tested by the developer. See README.md#ai-usage.
#
# BELIEF backend image. Configuration comes from the environment at run time
# (docs/dev.md#containers-and-kubernetes); no secret is ever built into it.
FROM python:3.14-slim@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76

# Reported by /metrics as app_build_info{version}; pass the git SHA when building.
ARG APP_VERSION=unknown
ENV APP_VERSION=$APP_VERSION \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UPLOAD_DIR=/var/lib/belief/uploads

WORKDIR /app

# Dependencies first, so code-only changes reuse this layer.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py ./
COPY core ./core
COPY adapter ./adapter
COPY application ./application

# Run as a fixed non-root user; the uploads directory is its only writable path.
RUN mkdir -p /var/lib/belief/uploads/posts && chown -R 1000:1000 /var/lib/belief
USER 1000:1000

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "20"]
