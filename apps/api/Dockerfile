# The API, and the backups with another command (the repo root's compose.yaml).
FROM python:3.13-slim-trixie
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
COPY --from=docker.io/rclone/rclone:1.76.1 /usr/local/bin/rclone /usr/local/bin/rclone
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH=/app/.venv/bin:$PATH \
	PYTHONPATH=/app/src PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
# Chromium, for the PDFs.
RUN playwright install --with-deps --only-shell chromium && rm -rf /var/lib/apt/lists/*
COPY src ./src
COPY scripts ./scripts
COPY migrations ./migrations
RUN useradd --create-home --uid 1000 app && install -d -o app -g app /data
USER app
EXPOSE 3001
# One process: the limit on failed logins and the PDF queue are in its memory.
CMD ["sh", "-c", "python -m app.migrate && exec uvicorn app.main:app --host 0.0.0.0 --port 3001"]
