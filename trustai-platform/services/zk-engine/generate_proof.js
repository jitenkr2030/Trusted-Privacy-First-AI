#!/usr/bin/env node
/**
 * TrustAI ZK Proof Engine
 * Zero-knowledge proof generation and verification
 * Supports Circom circuits and Halo2 proofs
 */

const express = require('express');
const cors = require('cors');
const { exec } = require('child_process');
const fs = require('fs').promises;
const path = require('path');
const crypto = require('crypto');
const helmet = require('helmet');

const app = express();
const PORT = process.env.PORT || 8083;

// Middleware
app.use(helmet());
app.use(cors());
app.use(express.json({ limit: '50mb' }));

// Global configuration
const ZK_CONFIG = {
    circuits_dir: './circuits',
    proofs_dir: './proofs',
    witness_dir: './witness',
    temp_dir: './temp',
    attestation_required: true
};

// Utility functions
const hashData = (data) => {
    return crypto.createHash('sha256').update(JSON.stringify(data)).digest('hex');
};

const sleep = (ms) => new Promise(resolve => setTimeout(resolve, ms));

// Circuit Builder
class CircuitBuilder {
    constructor() {
        this.circuits = new Map();
    }

    async buildCircuit(circuitSpec) {
        const { name, inputs, constraints } = circuitSpec;
        
        // Generate circuit in Circom format
        const circomCode = this.generateCircomCode(name, inputs, constraints);
        
        // Save circuit file
        const circuitPath = path.join(ZK_CONFIG.circuits_dir, `${name}.circom`);
        await fs.writeFile(circuitPath, circomCode);
        
        // Compile circuit
        await this.compileCircuit(name);
        
        // Store circuit metadata
        this.circuits.set(name, {
            name,
            spec: circuitSpec,
            compiled: true,
            created_at: new Date().toISOString()
        });

        return {
            circuit_id: name,
            status: 'compiled',
            circuit_path: circuitPath
        };
    }

    generateCircomCode(name, inputs, constraints) {
        let code = `pragma circom 2.0.0;\n\n`;
        code += `template ${name}() {\n`;
        
        // Input signals
        inputs.forEach(input => {
            code += `    signal input ${input.name};\n`;
        });
        
        // Output signals
        const outputs = constraints.map(c => c.output).filter(Boolean);
        outputs.forEach(output => {
            code += `    signal output ${output};\n`;
        });
        
        code += `\n`;
        
        // Generate constraints based on spec
        constraints.forEach(constraint => {
            code += `    ${constraint.expression} === ${constraint.expected};\n`;
        });
        
        code += `}\n\n`;
        code += `component main = ${name}();`;
        
        return code;
    }

    async compileCircuit(circuitName) {
        return new Promise((resolve, reject) => {
            const circuitPath = path.join(ZK_CONFIG.circuits_dir, `${circuitName}.circom`);
            const command = `circom ${circuitPath} --r1cs --wasm --sym`;
            
            exec(command, (error, stdout, stderr) => {
                if (error) {
                    console.error(`Circuit compilation failed: ${stderr}`);
                    reject(new Error(`Circuit compilation failed: ${stderr}`));
                } else {
                    console.log(`Circuit ${circuitName} compiled successfully`);
                    resolve({ success: true });
                }
            });
        });
    }
}

// Prover Farm
class ProverFarm {
    constructor() {
        this.provers = new Map();
        this.proofQueue = [];
        this.activeProofs = new Map();
    }

    async generateProof(circuitId, witnessData, attestationData = null) {
        // Verify attestation if required
        if (ZK_CONFIG.attestation_required && attestationData) {
            const isValid = await this.verifyAttestation(attestationData);
            if (!isValid) {
                throw new Error('Invalid attestation data');
            }
        }

        const proofId = crypto.randomUUID();
        const proofRequest = {
            proofId,
            circuitId,
            witnessData,
            attestationData,
            status: 'pending',
            created_at: new Date().toISOString()
        };

        this.proofQueue.push(proofRequest);
        this.activeProofs.set(proofId, proofRequest);

        // Process proof generation
        this.processProofQueue();

        return {
            proof_id: proofId,
            status: 'queued',
            estimated_time: '30-60 seconds'
        };
    }

    async processProofQueue() {
        while (this.proofQueue.length > 0) {
            const proofRequest = this.proofQueue.shift();
            
            try {
                proofRequest.status = 'generating';
                
                // Generate witness
                const witnessPath = await this.generateWitness(proofRequest);
                
                // Generate proof
                const proofPath = await this.generateSNARKProof(proofRequest, witnessPath);
                
                // Verify proof
                const isValid = await this.verifyProof(proofRequest.circuitId, proofPath);
                
                proofRequest.status = isValid ? 'completed' : 'failed';
                proofRequest.completed_at = new Date().toISOString();
                proofRequest.proof_path = proofPath;
                proofRequest.valid = isValid;

                // Store proof metadata
                await this.storeProofMetadata(proofRequest);

            } catch (error) {
                proofRequest.status = 'failed';
                proofRequest.error = error.message;
                proofRequest.completed_at = new Date().toISOString();
            }
        }
    }

    async generateWitness(proofRequest) {
        const { proofId, circuitId, witnessData } = proofRequest;
        
        // Create witness input file
        const witnessPath = path.join(ZK_CONFIG.witness_dir, `${proofId}_witness.json`);
        await fs.writeFile(witnessPath, JSON.stringify(witnessData, null, 2));
        
        // Generate witness using compiled circuit
        const wasmPath = path.join(ZK_CONFIG.circuits_dir, `${circuitId}_js`, `${circuitId}.wasm`);
        const command = `node ${wasmPath} ${witnessPath} ${witnessPath.replace('.json', '_wtns.json')}`;
        
        return new Promise((resolve, reject) => {
            exec(command, (error, stdout, stderr) => {
                if (error) {
                    reject(new Error(`Witness generation failed: ${stderr}`));
                } else {
                    resolve(witnessPath.replace('.json', '_wtns.json'));
                }
            });
        });
    }

    async generateSNARKProof(proofRequest, witnessPath) {
        const { proofId, circuitId } = proofRequest;
        
        const r1csPath = path.join(ZK_CONFIG.circuits_dir, `${circuitId}.r1cs`);
        const provingKeyPath = path.join(ZK_CONFIG.circuits_dir, `${circuitId}_proving_key.zkey`);
        const proofPath = path.join(ZK_CONFIG.proofs_dir, `${proofId}_proof.json`);
        const publicPath = path.join(ZK_CONFIG.proofs_dir, `${proofId}_public.json`);
        
        // Generate proof using snarkjs
        const command = `snarkjs groth16 prove ${r1csPath} ${provingKeyPath} ${witnessPath} ${proofPath} ${publicPath}`;
        
        return new Promise((resolve, reject) => {
            exec(command, (error, stdout, stderr) => {
                if (error) {
                    reject(new Error(`Proof generation failed: ${stderr}`));
                } else {
                    resolve({ proofPath, publicPath });
                }
            });
        });
    }

    async verifyProof(circuitId, proofData) {
        const { proofPath, publicPath } = proofData;
        
        const verificationKeyPath = path.join(ZK_CONFIG.circuits_dir, `${circuitId}_verification_key.json`);
        const command = `snarkjs groth16 verify ${verificationKeyPath} ${publicPath} ${proofPath}`;
        
        return new Promise((resolve, reject) => {
            exec(command, (error, stdout, stderr) => {
                if (error) {
                    resolve(false); // Verification failed
                } else {
                    resolve(stdout.includes('OK!'));
                }
            });
        });
    }

    async verifyAttestation(attestationData) {
        // In production, verify actual attestation signatures
        // This is a simplified verification
        const required_fields = ['enclave_hash', 'software_hash', 'signature'];
        return required_fields.every(field => attestationData[field]);
    }

    async storeProofMetadata(proofRequest) {
        const metadata = {
            proof_id: proofRequest.proofId,
            circuit_id: proofRequest.circuitId,
            status: proofRequest.status,
            created_at: proofRequest.created_at,
            completed_at: proofRequest.completed_at,
            attestation_verified: !!proofRequest.attestationData,
            valid: proofRequest.valid
        };

        const metadataPath = path.join(ZK_CONFIG.proofs_dir, `${proofRequest.proofId}_metadata.json`);
        await fs.writeFile(metadataPath, JSON.stringify(metadata, null, 2));
    }
}

// Audit Logger
class AuditLogger {
    constructor() {
        this.auditLog = [];
    }

    async logEvent(eventType, data, attestationHash = null) {
        const auditEntry = {
            event_id: crypto.randomUUID(),
            event_type: eventType,
            data_hash: hashData(data),
            attestation_hash: attestationHash,
            timestamp: new Date().toISOString(),
            service: 'zk-engine'
        };

        this.auditLog.push(auditEntry);
        
        // In production, append to immutable log (blockchain, append-only database, etc.)
        console.log('Audit event:', auditEntry);
        
        return auditEntry.event_id;
    }

    async generateAuditReport(events) {
        return {
            report_id: crypto.randomUUID(),
            generated_at: new Date().toISOString(),
            events: events,
            integrity_hash: hashData(events),
            attestation_proof: "proof_of_immutability"
        };
    }
}

// Global instances
const circuitBuilder = new CircuitBuilder();
const proverFarm = new ProverFarm();
const auditLogger = new AuditLogger();

// API Routes

app.get('/health', (req, res) => {
    res.json({
        status: 'healthy',
        service: 'zk-proof-engine',
        timestamp: new Date().toISOString(),
        capabilities: {
            circuits_compiled: circuitBuilder.circuits.size,
            active_proofs: proverFarm.activeProofs.size,
            proof_queue_size: proverFarm.proofQueue.length
        }
    });
});

app.post('/v1/circuits/build', async (req, res) => {
    try {
        const { circuit_spec } = req.body;
        
        const result = await circuitBuilder.buildCircuit(circuit_spec);
        
        await auditLogger.logEvent('circuit_built', {
            circuit_id: result.circuit_id,
            circuit_spec
        });
        
        res.json(result);
    } catch (error) {
        console.error('Circuit building failed:', error);
        res.status(500).json({ error: error.message });
    }
});

app.get('/v1/circuits', async (req, res) => {
    const circuits = Array.from(circuitBuilder.circuits.values()).map(circuit => ({
        circuit_id: circuit.name,
        spec: circuit.spec,
        compiled: circuit.compiled,
        created_at: circuit.created_at
    }));
    
    res.json({ circuits });
});

app.post('/v1/proofs/generate', async (req, res) => {
    try {
        const { circuit_id, witness_data, attestation_data } = req.body;
        
        const result = await proverFarm.generateProof(circuit_id, witness_data, attestation_data);
        
        await auditLogger.logEvent('proof_generation_started', {
            proof_id: result.proof_id,
            circuit_id,
            attestation_data: !!attestation_data
        });
        
        res.json(result);
    } catch (error) {
        console.error('Proof generation failed:', error);
        res.status(500).json({ error: error.message });
    }
});

app.get('/v1/proofs/:proofId/status', async (req, res) => {
    const { proofId } = req.params;
    
    const proofRequest = proverFarm.activeProofs.get(proofId) || 
                        proverFarm.proofQueue.find(p => p.proofId === proofId);
    
    if (!proofRequest) {
        return res.status(404).json({ error: 'Proof not found' });
    }
    
    res.json({
        proof_id: proofRequest.proofId,
        status: proofRequest.status,
        circuit_id: proofRequest.circuitId,
        created_at: proofRequest.created_at,
        completed_at: proofRequest.completed_at,
        error: proofRequest.error,
        estimated_completion: proofRequest.status === 'pending' ? '30-60 seconds' : null
    });
});

app.get('/v1/proofs/:proofId', async (req, res) => {
    const { proofId } = req.params;
    
    try {
        // Load proof files
        const proofPath = path.join(ZK_CONFIG.proofs_dir, `${proofId}_proof.json`);
        const publicPath = path.join(ZK_CONFIG.proofs_dir, `${proofId}_public.json`);
        const metadataPath = path.join(ZK_CONFIG.proofs_dir, `${proofId}_metadata.json`);
        
        const [proofData, publicData, metadata] = await Promise.all([
            fs.readFile(proofPath, 'utf8').catch(() => null),
            fs.readFile(publicPath, 'utf8').catch(() => null),
            fs.readFile(metadataPath, 'utf8').catch(() => null)
        ]);
        
        if (!proofData || !metadata) {
            return res.status(404).json({ error: 'Proof not found or not completed' });
        }
        
        res.json({
            proof: JSON.parse(proofData),
            public_inputs: publicData ? JSON.parse(publicData) : null,
            metadata: JSON.parse(metadata)
        });
        
    } catch (error) {
        res.status(500).json({ error: error.message });
    }
});

app.post('/v1/proofs/verify', async (req, res) => {
    try {
        const { circuit_id, proof_data, public_inputs } = req.body;
        
        // Create temporary files for verification
        const tempProofPath = path.join(ZK_CONFIG.temp_dir, `verify_${Date.now()}_proof.json`);
        const tempPublicPath = path.join(ZK_CONFIG.temp_dir, `verify_${Date.now()}_public.json`);
        
        await fs.writeFile(tempProofPath, JSON.stringify(proof_data));
        await fs.writeFile(tempPublicPath, JSON.stringify(public_inputs));
        
        const verificationKeyPath = path.join(ZK_CONFIG.circuits_dir, `${circuit_id}_verification_key.json`);
        const command = `snarkjs groth16 verify ${verificationKeyPath} ${tempPublicPath} ${tempProofPath}`;
        
        exec(command, async (error, stdout, stderr) => {
            // Clean up temp files
            try {
                await fs.unlink(tempProofPath);
                await fs.unlink(tempPublicPath);
            } catch (cleanupError) {
                // Ignore cleanup errors
            }
            
            const isValid = !error && stdout.includes('OK!');
            
            await auditLogger.logEvent('proof_verification', {
                circuit_id,
                is_valid: isValid,
                proof_hash: hashData(proof_data)
            });
            
            res.json({
                valid: isValid,
                verification_output: stdout,
                error: stderr
            });
        });
        
    } catch (error) {
        res.status(500).json({ error: error.message });
    }
});

app.post('/v1/audit/generate', async (req, res) => {
    try {
        const { events } = req.body;
        
        const report = await auditLogger.generateAuditReport(events);
        
        await auditLogger.logEvent('audit_report_generated', {
            report_id: report.report_id,
            event_count: events.length
        });
        
        res.json(report);
    } catch (error) {
        res.status(500).json({ error: error.message });
    }
});

app.get('/v1/audit/logs', async (req, res) => {
    res.json({
        audit_events: auditLogger.auditLog.slice(-100) // Last 100 events
    });
});

// Background tasks
async function cleanupCompletedProofs() {
    while (true) {
        try {
            const completedProofs = Array.from(proverFarm.activeProofs.entries())
                .filter(([_, request]) => ['completed', 'failed'].includes(request.status));
            
            for (const [proofId, request] of completedProofs) {
                proverFarm.activeProofs.delete(proofId);
                console.log(`Cleaned up proof ${proofId} with status: ${request.status}`);
            }
            
            await sleep(300000); // Clean up every 5 minutes
            
        } catch (error) {
            console.error('Cleanup task failed:', error);
            await sleep(600000); // Retry after 10 minutes
        }
    }
}

// Initialize directories and start server
async function initialize() {
    // Create required directories
    const dirs = [ZK_CONFIG.circuits_dir, ZK_CONFIG.proofs_dir, ZK_CONFIG.witness_dir, ZK_CONFIG.temp_dir];
    for (const dir of dirs) {
        try {
            await fs.mkdir(dir, { recursive: true });
        } catch (error) {
            console.log(`Directory ${dir} already exists`);
        }
    }
    
    // Start cleanup task
    cleanupCompletedProofs();
    
    console.log(`ZK Proof Engine server starting on port ${PORT}`);
    console.log(`Directories initialized: ${dirs.join(', ')}`);
}

initialize().catch(console.error);

app.listen(PORT, () => {
    console.log(`ZK Proof Engine listening on port ${PORT}`);
});

// Graceful shutdown
process.on('SIGTERM', () => {
    console.log('Received SIGTERM, shutting down gracefully');
    process.exit(0);
});

process.on('SIGINT', () => {
    console.log('Received SIGINT, shutting down gracefully');
    process.exit(0);
});
