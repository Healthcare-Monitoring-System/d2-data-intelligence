# Multi-stage build for D2 Data & Intelligence
# Stage 1: Builder
FROM python:3.11-slim AS builder

ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

# Copy requirements and install Python dependencies. Pin Docker to the CPU
# PyTorch wheel so CI/local builds do not pull the CUDA runtime stack. ------> chang>>> ARG TORCH_VERSION=2.5.1+cpu
RUN python -m venv "$VIRTUAL_ENV"
COPY requirements.txt .
ARG TORCH_VERSION=2.5.1
RUN pip install --upgrade pip setuptools wheel \
    && pip install \
        --index-url https://download.pytorch.org/whl/cpu \
        --extra-index-url https://pypi.org/simple \
        "torch==${TORCH_VERSION}" \
    && pip install -r requirements.txt

# Stage 2: Runtime
FROM python:3.11-slim

WORKDIR /app

ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install runtime dependencies (minimal)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Copy Python packages from builder
COPY --from=builder /opt/venv /opt/venv

# Copy application code
COPY src/ ./src/

# Create non-root user for security
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /app/checkpoints \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Default command (API service); can be overridden for worker
CMD ["uvicorn", "d2.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
