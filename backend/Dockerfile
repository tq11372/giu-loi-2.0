FROM python:3.13-slim

WORKDIR /app

RUN pip install --no-cache-dir uv \
  && adduser --disabled-password --gecos "" appuser

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app
COPY scripts ./scripts
COPY alembic.ini ./alembic.ini
COPY alembic ./alembic
RUN chown -R appuser:appuser /app

USER appuser

ENV PORT=8000
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD /app/.venv/bin/python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/api/v1/health')"

CMD ["sh", "-c", "/app/.venv/bin/uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
