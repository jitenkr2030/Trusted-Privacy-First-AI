# MarketPulse ZK Proof Engine Docker Image
FROM node:18-alpine as builder

# Install build dependencies
RUN apk add --no-cache \
    python3 \
    make \
    g++ \
    git

# Create app directory
WORKDIR /app

# Copy package files
COPY services/zk-engine/package*.json ./

# Install dependencies
RUN npm ci --only=production && npm cache clean --force

# Production stage
FROM node:18-alpine as production

# Install runtime dependencies
RUN apk add --no-cache \
    curl \
    python3 \
    git \
    openssh-client

# Create app user
RUN addgroup -g 1001 marketpulse && \
    adduser -u 1001 -G marketpulse -s /bin/sh -D marketpulse

# Create app directory
WORKDIR /app

# Copy node modules and application code
COPY --chown=marketpulse:marketpulse --from=builder /app/node_modules ./node_modules
COPY --chown=marketpulse:marketpulse services/zk-engine/ .

# Create necessary directories
RUN mkdir -p /app/proofs /app/circuits /app/logs && \
    chown -R marketpulse:marketpulse /app

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8083/health || exit 1

# Switch to non-root user
USER marketpulse

# Expose port
EXPOSE 8083

# Environment variables
ENV NODE_ENV=production
ENV PORT=8083

# Run application
CMD ["node", "generate_proof.js"]