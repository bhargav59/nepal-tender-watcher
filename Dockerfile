FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium \
    chromium-driver \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY fixtures ./fixtures

RUN pip install --no-cache-dir .

VOLUME ["/app/data", "/app/output"]
ENTRYPOINT ["tender-watcher"]
CMD ["run", "--source", "ppmo"]
