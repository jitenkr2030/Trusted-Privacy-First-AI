# MarketPulse Federated Learning Orchestrator Docker Image
FROM python:3.11-slim as builder

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy requirements and install Python dependencies
COPY services/federated-orch/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Production stage
FROM python:3.11-slim as production

# Install runtime dependencies
RUN apt-get update && apt-get install -y \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create app user
RUN groupadd -r marketpulse && useradd -r -g marketpulse marketpulse

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Create app directory
WORKDIR /app

# Copy application code
COPY --chown=marketpulse:marketpulse services/federated-orch/ .

# Create necessary directories
RUN mkdir -p /app/logs /app/models /app/rounds && \
    chown -R marketpulse:marketpulse /app

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8082/health || exit 1

# Switch to non-root user
USER marketpulse

# Expose port
EXPOSE 8082

# Environment variables
ENV PYTHONUNBUFFERED=1
ENV ORCHESTRATOR_MODE=production

# Run application
CMD ["uvicorn", "orchestrator:app", "--host", "0.0.0.0", "--port", "8082"]