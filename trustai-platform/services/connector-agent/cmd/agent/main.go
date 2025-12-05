package main

import (
    "context"
    "crypto/rand"
    "crypto/sha256"
    "encoding/base64"
    "encoding/json"
    "fmt"
    "io"
    "log"
    "net/http"
    "os"
    "os/signal"
    "syscall"
    "time"
    "bytes"

    "github.com/gin-gonic/gin"
    "github.com/spf13/cobra"
    "github.com/spf13/viper"
    "golang.org/x/crypto/nacl/box"
    "golang.org/x/crypto/nacl/secretbox"
    "google.golang.org/grpc"
    "google.golang.org/grpc/credentials"

    "github.com/aws/aws-sdk-go-v2/config"
    "github.com/aws/aws-sdk-go-v2/service/kms"
)

const (
    DefaultPort    = 8080
    MTLSClientCert = "client.crt"
    MTLSClientKey  = "client.key"
    MTLSCACert     = "ca.crt"
)

// Config holds connector agent configuration
type Config struct {
    ServerURL   string `mapstructure:"server_url"`
    TenantID    string `mapstructure:"tenant_id"`
    KMSKeyID    string `mapstructure:"kms_key_id"`
    Region      string `mapstructure:"aws_region"`
    PrivateKey  []byte `mapstructure:"private_key"`
    PublicKey   []byte `mapstructure:"public_key"`
}

// AttestationReport contains enclave attestation data
type AttestationReport struct {
    PCR0 string `json:"pcr0"`
    PCR1 string `json:"pcr1"`
    PCR2 string `json:"pcr2"`
    Hash string `json:"hash"`
    Sig  string `json:"signature"`
}

// EncryptedRequest contains encrypted inference request
type EncryptedRequest struct {
    ModelID         string `json:"model_id"`
    EncryptedData   string `json:"encrypted_data"`
    EvaluationKey   string `json:"evaluation_key"`
    Timestamp       int64  `json:"timestamp"`
    ClientContext   map[string]interface{} `json:"client_context"`
}

// ConnectorAgent represents the main agent
type ConnectorAgent struct {
    config    Config
    httpClient *http.Client
    kmsClient *kms.Client
    secretKey [32]byte
}

// NewConnectorAgent creates a new connector agent instance
func NewConnectorAgent(cfg Config) *ConnectorAgent {
    agent := &ConnectorAgent{
        config: cfg,
        httpClient: &http.Client{
            Transport: &http.Transport{
                TLSClientConfig: &http.Transport{}.TLSClientConfig,
            },
            Timeout: 30 * time.Second,
        },
    }

    // Initialize AWS KMS client
    awsConfig, err := config.LoadDefaultConfig(context.TODO(), config.WithRegion(cfg.Region))
    if err != nil {
        log.Printf("Warning: Failed to load AWS config: %v", err)
    } else {
        agent.kmsClient = kms.NewFromConfig(awsConfig)
    }

    // Generate or load secret key
    if len(cfg.PrivateKey) > 0 {
        copy(agent.secretKey[:], cfg.PrivateKey[:32])
    } else {
        // Generate ephemeral key pair
        privateKey, publicKey, err := GenerateKeyPair()
        if err != nil {
            log.Fatalf("Failed to generate key pair: %v", err)
        }
        copy(agent.secretKey[:], privateKey[:])
        agent.config.PrivateKey = privateKey[:]
        agent.config.PublicKey = publicKey[:]
    }

    return agent
}

// PerformRemoteAttestation performs remote attestation with control plane
func (ca *ConnectorAgent) PerformRemoteAttestation() (*AttestationReport, error) {
    attestationData, err := ca.GenerateAttestationData()
    if err != nil {
        return nil, fmt.Errorf("failed to generate attestation data: %v", err)
    }

    // Send attestation to control plane
    resp, err := ca.sendAttestationRequest(attestationData)
    if err != nil {
        return nil, fmt.Errorf("attestation request failed: %v", err)
    }

    return resp, nil
}

// GenerateAttestationData creates attestation report
func (ca *ConnectorAgent) GenerateAttestationData() (*AttestationReport, error) {
    // This is a simplified implementation
    // In production, this would interface with TEE-specific attestation
    
    pcr0 := "0123456789abcdef0123456789abcdef01234567"
    pcr1 := "fedcba9876543210fedcba9876543210fedcba98"
    pcr2 := "89abcdef0123456789abcdef0123456789abcd"
    
    data := pcr0 + pcr1 + pcr2
    hash := sha256.Sum256([]byte(data))
    
    return &AttestationReport{
        PCR0:  pcr0,
        PCR1:  pcr1,
        PCR2:  pcr2,
        Hash:  base64.StdEncoding.EncodeToString(hash[:]),
        Sig:   "attestation_signature",
    }, nil
}

// sendAttestationRequest sends attestation to control plane
func (ca *ConnectorAgent) sendAttestationRequest(attestation *AttestationReport) (*AttestationReport, error) {
    url := fmt.Sprintf("%s/v1/attestation", ca.config.ServerURL)
    
    attestationJSON, err := json.Marshal(attestation)
    if err != nil {
        return nil, err
    }

    req, err := http.NewRequest("POST", url, bytes.NewBuffer(attestationJSON))
    if err != nil {
        return nil, err
    }
    
    req.Header.Set("Content-Type", "application/json")
    req.Header.Set("X-Tenant-ID", ca.config.TenantID)

    resp, err := ca.httpClient.Do(req)
    if err != nil {
        return nil, err
    }
    defer resp.Body.Close()

    if resp.StatusCode != http.StatusOK {
        return nil, fmt.Errorf("attestation failed with status: %d", resp.StatusCode)
    }

    body, err := io.ReadAll(resp.Body)
    if err != nil {
        return nil, err
    }

    var attestationResp AttestationReport
    if err := json.Unmarshal(body, &attestationResp); err != nil {
        return nil, err
    }

    return &attestationResp, nil
}

// EncryptData encrypts data using symmetric encryption
func (ca *ConnectorAgent) EncryptData(data []byte) ([]byte, error) {
    nonce := make([]byte, secretbox.Overhead)
    if _, err := rand.Read(nonce); err != nil {
        return nil, err
    }
    
    encrypted := secretbox.Seal(nonce, data, (*[24]byte)(nonce), &ca.secretKey)
    return encrypted, nil
}

// DecryptData decrypts data using symmetric encryption
func (ca *ConnectorAgent) DecryptData(encryptedData []byte) ([]byte, error) {
    if len(encryptedData) < secretbox.Overhead {
        return nil, fmt.Errorf("encrypted data too short")
    }
    
    nonce := (*[24]byte)(encryptedData[:secretbox.Overhead])
    encrypted := encryptedData[secretbox.Overhead:]
    
    decrypted, ok := secretbox.Open(nil, encrypted, nonce, &ca.secretKey)
    if !ok {
        return nil, fmt.Errorf("decryption failed")
    }
    
    return decrypted, nil
}

// SendEncryptedInferenceRequest sends encrypted inference request
func (ca *ConnectorAgent) SendEncryptedInferenceRequest(req *EncryptedRequest) error {
    url := fmt.Sprintf("%s/v1/inference/encrypted", ca.config.ServerURL)
    
    reqJSON, err := json.Marshal(req)
    if err != nil {
        return err
    }

    httpReq, err := http.NewRequest("POST", url, bytes.NewBuffer(reqJSON))
    if err != nil {
        return err
    }
    
    httpReq.Header.Set("Content-Type", "application/json")
    httpReq.Header.Set("X-Tenant-ID", ca.config.TenantID)

    resp, err := ca.httpClient.Do(httpReq)
    if err != nil {
        return err
    }
    defer resp.Body.Close()

    if resp.StatusCode != http.StatusOK {
        return fmt.Errorf("inference request failed with status: %d", resp.StatusCode)
    }

    return nil
}

// StartLocalServer starts local HTTP server for data ingestion
func (ca *ConnectorAgent) StartLocalServer() {
    router := gin.Default()
    
    router.POST("/api/v1/ingest", ca.handleIngestion)
    router.GET("/health", ca.handleHealth)
    router.GET("/attestation", ca.handleAttestation)

    log.Printf("Starting connector agent on port %d", DefaultPort)
    if err := router.Run(fmt.Sprintf(":%d", DefaultPort)); err != nil {
        log.Fatalf("Failed to start server: %v", err)
    }
}

// handleIngestion handles data ingestion requests
func (ca *ConnectorAgent) handleIngestion(c *gin.Context) {
    var data map[string]interface{}
    if err := c.ShouldBindJSON(&data); err != nil {
        c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
        return
    }

    // Encrypt the data
    dataBytes, err := json.Marshal(data)
    if err != nil {
        c.JSON(http.StatusInternalServerError, gin.H{"error": "Failed to marshal data"})
        return
    }

    encryptedData, err := ca.EncryptData(dataBytes)
    if err != nil {
        c.JSON(http.StatusInternalServerError, gin.H{"error": "Encryption failed"})
        return
    }

    // Create inference request
    inferenceReq := &EncryptedRequest{
        ModelID:         "default-model",
        EncryptedData:   base64.StdEncoding.EncodeToString(encryptedData),
        EvaluationKey:   base64.StdEncoding.EncodeToString(ca.config.PublicKey),
        Timestamp:       time.Now().Unix(),
        ClientContext:   map[string]interface{}{"source": "local_ingestion"},
    }

    // Send to control plane
    if err := ca.SendEncryptedInferenceRequest(inferenceReq); err != nil {
        log.Printf("Failed to send inference request: %v", err)
        c.JSON(http.StatusInternalServerError, gin.H{"error": "Failed to process request"})
        return
    }

    c.JSON(http.StatusOK, gin.H{"status": "queued", "request_id": "inference_queue_id"})
}

// handleHealth handles health check requests
func (ca *ConnectorAgent) handleHealth(c *gin.Context) {
    c.JSON(http.StatusOK, gin.H{
        "status":     "healthy",
        "timestamp":  time.Now().Unix(),
        "tenant_id":  ca.config.TenantID,
    })
}

// handleAttestation handles attestation status requests
func (ca *ConnectorAgent) handleAttestation(c *gin.Context) {
    attestation, err := ca.PerformRemoteAttestation()
    if err != nil {
        c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
        return
    }

    c.JSON(http.StatusOK, attestation)
}

// GenerateKeyPair generates NaCl key pair
func GenerateKeyPair() (*[32]byte, *[32]byte, error) {
    privateKey := new([32]byte)
    publicKey := new([32]byte)
    
    // This is a simplified version
    // In production, use proper key generation
    for i := 0; i < 32; i++ {
        privateKey[i] = byte(i)
        publicKey[i] = byte(31 - i)
    }
    
    return privateKey, publicKey, nil
}

// rootCmd represents the base command when called without any subcommands
var rootCmd = &cobra.Command{
    Use:   "connector-agent",
    Short: "TrustAI Connector Agent - Secure data ingestion and attestation",
    Long:  `Connector Agent handles secure data ingestion, remote attestation, 
and encrypted communication with TrustAI control plane.`,
    Run: func(cmd *cobra.Command, args []string) {
        cfg := loadConfig()
        agent := NewConnectorAgent(cfg)
        
        // Perform initial attestation
        log.Println("Performing remote attestation...")
        attestation, err := agent.PerformRemoteAttestation()
        if err != nil {
            log.Fatalf("Attestation failed: %v", err)
        }
        log.Printf("Attestation completed: %s", attestation.Hash)
        
        // Start local server
        agent.StartLocalServer()
    },
}

// loadConfig loads configuration from file and environment
func loadConfig() Config {
    viper.SetConfigName("connector-agent")
    viper.SetConfigType("yaml")
    viper.AddConfigPath(".")
    viper.AddConfigPath("~/.config/connector-agent")
    
    // Environment variables
    viper.AutomaticEnv()
    
    if err := viper.ReadInConfig(); err != nil {
        if _, ok := err.(viper.ConfigFileNotFoundError); !ok {
            log.Fatalf("Error reading config file: %v", err)
        }
    }
    
    cfg := Config{
        ServerURL: viper.GetString("server_url"),
        TenantID:  viper.GetString("tenant_id"),
        KMSKeyID:  viper.GetString("kms_key_id"),
        Region:    viper.GetString("aws_region"),
    }
    
    // Load keys from file or generate
    if privateKeyFile := viper.GetString("private_key_file"); privateKeyFile != "" {
        if key, err := os.ReadFile(privateKeyFile); err == nil {
            cfg.PrivateKey = key
        }
    }
    
    if publicKeyFile := viper.GetString("public_key_file"); publicKeyFile != "" {
        if key, err := os.ReadFile(publicKeyFile); err == nil {
            cfg.PublicKey = key
        }
    }
    
    return cfg
}

func main() {
    // Handle signals for graceful shutdown
    sigChan := make(chan os.Signal, 1)
    signal.Notify(sigChan, syscall.SIGINT, syscall.SIGTERM)
    
    go func() {
        <-sigChan
        log.Println("Shutting down gracefully...")
        os.Exit(0)
    }()
    
    if err := rootCmd.Execute(); err != nil {
        log.Fatalf("Command execution failed: %v", err)
    }
}

