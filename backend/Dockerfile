# Haya API for Render (or any container host). Build from backend/:  docker build -t haya-api .
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

# DejaVu: a Unicode font for the PDF report (Arial only exists on Macs).
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
  && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY app ./app

RUN useradd --uid 10001 --home /app --shell /sbin/nologin appuser
USER appuser

# Render sets PORT. --proxy-headers: Render sits behind a proxy, so read the visitor's
# address from its headers (used, scrambled, for the one-interview-per-person limit).
ENV PATH="/app/.venv/bin:$PATH"
CMD ["sh", "-c", "uvicorn app.api:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
