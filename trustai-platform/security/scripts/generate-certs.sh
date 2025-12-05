#!/bin/bash
# Certificate Generation Script for TrustAI
# Creates mTLS certificates for secure communication

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CERT_DIR="$(dirname "$SCRIPT_DIR")/certificates"
CA_CERT="$CERT_DIR/ca.crt"
CA_KEY="$CERT_DIR/ca.key"
CA_SERIAL="$CERT_DIR/ca.srl"

# Create certificates directory
mkdir -p "$CERT_DIR"

echo "Generating TrustAI TLS Certificates..."

# Generate CA private key
openssl genrsa -out "$CA_KEY" 4096
chmod 600 "$CA_KEY"

# Generate CA certificate
openssl req -new -x509 -days 3650 -key "$CA_KEY" -out "$CA_CERT" \
    -subj "/C=US/ST=CA/L=San Francisco/O=TrustAI/OU=Security/CN=TrustAI-CA"

# Generate server certificate
openssl genrsa -out "$CERT_DIR/server.key" 2048
chmod 600 "$CERT_DIR/server.key"

# Generate server certificate request
openssl req -new -key "$CERT_DIR/server.key" -out "$CERT_DIR/server.csr" \
    -subj "/C=US/ST=CA/L=San Francisco/O=TrustAI/OU=Server/CN=api.trustai.ai"

# Sign server certificate
openssl x509 -req -days 365 -in "$CERT_DIR/server.csr" \
    -CA "$CA_CERT" -CAkey "$CA_KEY" -CAcreateserial \
    -out "$CERT_DIR/server.crt"

# Generate client certificate
openssl genrsa -out "$CERT_DIR/client.key" 2048
chmod 600 "$CERT_DIR/client.key"

# Generate client certificate request
openssl req -new -key "$CERT_DIR/client.key" -out "$CERT_DIR/client.csr" \
    -subj "/C=US/ST=CA/L=San Francisco/O=TrustAI/OU=Client/CN=trustai-client"

# Sign client certificate
openssl x509 -req -days 365 -in "$CERT_DIR/client.csr" \
    -CA "$CA_CERT" -CAkey "$CA_KEY" -CAcreateserial \
    -out "$CERT_DIR/client.crt"

# Create client certificate in PKCS#12 format
openssl pkcs12 -export -out "$CERT_DIR/client.p12" \
    -inkey "$CERT_DIR/client.key" -in "$CERT_DIR/client.crt" \
    -name "trustai-client" -password pass:client_password

# Clean up CSRs
rm "$CERT_DIR/server.csr" "$CERT_DIR/client.csr"

echo "Certificates generated successfully!"
echo "CA Certificate: $CA_CERT"
echo "Server Certificate: $CERT_DIR/server.crt"
echo "Client Certificate: $CERT_DIR/client.crt"
echo "Client P12: $CERT_DIR/client.p12"

# Set proper permissions
chmod 644 "$CA_CERT" "$CERT_DIR/server.crt" "$CERT_DIR/client.crt"
chmod 600 "$CA_KEY" "$CERT_DIR/server.key" "$CERT_DIR/client.key" "$CERT_DIR/client.p12"

echo "Certificate generation complete!"
