# ── Stage 1: build / install dependencies ─────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /build

# System deps needed to compile tree-sitter grammars
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
COPY src/ src/

RUN pip install --upgrade pip \
 && pip install --no-cache-dir --prefix=/install .


# ── Stage 2: lean runtime image ───────────────────────────────────────────
FROM python:3.12-slim

WORKDIR /app

# Runtime system deps (git for repo cloning)
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application source
COPY src/ src/
COPY main.py .

# Directory for cloned repositories (can be mounted as a volume)
RUN mkdir -p /app/.codefabric/repos

# Run as a non-root user for security
RUN useradd --create-home --shell /bin/bash codefabric \
 && chown -R codefabric:codefabric /app
USER codefabric

EXPOSE 8000

# CODEFABRIC_HOST must be 0.0.0.0 inside Docker (set via docker-compose env)
CMD ["codefabric-web"]
