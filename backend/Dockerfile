# One image for both the API and the worker; docker-compose chooses the command.
FROM python:3.12-slim

# Install uv from PyPI (same version as on your machine)
RUN pip install --no-cache-dir uv==0.14.0

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Dependencies first: this layer is cached until pyproject.toml or uv.lock changes
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

# Then the application code
COPY . .

EXPOSE 8000
# WebSocket options: fans never send us anything big, and compressing small messages
# separately for every fan costs more memory and CPU than it saves
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*", \
     "--ws-max-size", "4096", "--ws-per-message-deflate", "false"]