# MarketPulse Connector Agent Docker Image
FROM golang:1.21-alpine as builder

# Install build dependencies
RUN apk add --no-cache \
    git \
    ca-certificates \
    tzdata \
    upx

# Create app directory
WORKDIR /app

# Copy go mod files
COPY services/connector-agent/go.mod services/connector-agent/go.sum ./
RUN go mod download

# Copy source code
COPY services/connector-agent/ .

# Build the application
RUN CGO_ENABLED=0 GOOS=linux go build -a -installsuffix cgo \
    -o /tmp/connector-agent ./cmd/agent/main.go

# Production stage
FROM alpine:3.18 as production

# Install runtime dependencies
RUN apk --no-cache add \
    ca-certificates \
    curl \
    tzdata

# Create app user
RUN addgroup -g 1001 marketpulse && \
    adduser -u 1001 -G marketpulse -s /bin/sh -D marketpulse

# Copy binary from builder
COPY --from=builder /tmp/connector-agent /usr/local/bin/connector-agent

# Create necessary directories
RUN mkdir -p /app/logs /app/config && \
    chown -R marketpulse:marketpulse /app

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost:8080/health || exit 1

# Switch to non-root user
USER marketpulse

# Expose port
EXPOSE 8080

# Set environment variables
ENV GIN_MODE=release

# Run application
CMD ["connector-agent"]