# MarketPulse FHE Cluster Worker Docker Image
FROM python:3.11-slim as builder

# Install system dependencies for ML libraries
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    gfortran \
    libblas-dev \
    liblapack-dev \
    libopenblas-dev \
    libatlas-base-dev \
    gfortran \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy worker requirements and install Python dependencies
COPY services/fhe-cluster/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Production stage
FROM python:3.11-slim as production

# Install runtime dependencies
RUN apt-get update && apt-get install -y \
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
COPY --chown=marketpulse:marketpulse services/fhe-cluster/ .

# Create necessary directories
RUN mkdir -p /app/logs /app/models /app/data && \
    chown -R marketpulse:marketpulse /app

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8081/health || exit 1

# Switch to non-root user
USER marketpulse

# Expose port
EXPOSE 8081

# Environment variables
ENV PYTHONUNBUFFERED=1
ENV WORKER_MODE=production

# Run application
CMD ["uvicorn", "worker:app", "--host", "0.0.0.0", "--port", "8081"]