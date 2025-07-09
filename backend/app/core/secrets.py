"""
Secure secrets management for the RAG Agent application.
Provides utilities for generating, validating, and managing secrets.
"""

import os
import secrets
import base64
import hashlib
from typing import Optional, Dict, Any
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import logging

logger = logging.getLogger(__name__)

class SecretsManager:
    """Manages application secrets securely"""
    
    def __init__(self, master_key: Optional[str] = None):
        self.master_key = master_key or os.environ.get("MASTER_KEY")
        self._cipher_suite = None
        
        if self.master_key:
            self._initialize_cipher()
    
    def _initialize_cipher(self):
        """Initialize cipher suite for encryption/decryption"""
        try:
            # Derive key from master key
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=b'rag_agent_salt',  # Use a proper salt in production
                iterations=100000,
            )
            key = base64.urlsafe_b64encode(kdf.derive(self.master_key.encode()))
            self._cipher_suite = Fernet(key)
            logger.info("Cipher suite initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize cipher suite: {e}")
            self._cipher_suite = None
    
    def encrypt_secret(self, secret: str) -> str:
        """Encrypt a secret string"""
        if not self._cipher_suite:
            raise ValueError("Cipher suite not initialized")
        
        try:
            encrypted = self._cipher_suite.encrypt(secret.encode())
            return base64.urlsafe_b64encode(encrypted).decode()
        except Exception as e:
            logger.error(f"Failed to encrypt secret: {e}")
            raise
    
    def decrypt_secret(self, encrypted_secret: str) -> str:
        """Decrypt a secret string"""
        if not self._cipher_suite:
            raise ValueError("Cipher suite not initialized")
        
        try:
            encrypted_bytes = base64.urlsafe_b64decode(encrypted_secret.encode())
            decrypted = self._cipher_suite.decrypt(encrypted_bytes)
            return decrypted.decode()
        except Exception as e:
            logger.error(f"Failed to decrypt secret: {e}")
            raise
    
    @staticmethod
    def generate_secret_key(length: int = 32) -> str:
        """Generate a cryptographically secure secret key"""
        return secrets.token_urlsafe(length)
    
    @staticmethod
    def generate_api_key(prefix: str = "rag", length: int = 32) -> str:
        """Generate a prefixed API key"""
        return f"{prefix}_{secrets.token_urlsafe(length)}"
    
    @staticmethod
    def validate_secret_strength(secret: str) -> Dict[str, Any]:
        """Validate the strength of a secret"""
        validation = {
            "valid": True,
            "score": 0,
            "issues": []
        }
        
        # Length check
        if len(secret) < 32:
            validation["issues"].append("Secret should be at least 32 characters long")
            validation["valid"] = False
        else:
            validation["score"] += 20
        
        # Character variety
        has_upper = any(c.isupper() for c in secret)
        has_lower = any(c.islower() for c in secret)
        has_digit = any(c.isdigit() for c in secret)
        has_special = any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?" for c in secret)
        
        variety_score = sum([has_upper, has_lower, has_digit, has_special])
        validation["score"] += variety_score * 10
        
        if variety_score < 3:
            validation["issues"].append("Secret should contain uppercase, lowercase, digits, and special characters")
            validation["valid"] = False
        
        # Entropy check
        entropy = len(set(secret)) / len(secret)
        if entropy < 0.5:
            validation["issues"].append("Secret has low entropy (too many repeated characters)")
            validation["valid"] = False
        else:
            validation["score"] += int(entropy * 30)
        
        # Common patterns
        if secret.lower() in ["password", "secret", "key"]:
            validation["issues"].append("Secret contains common words")
            validation["valid"] = False
        
        return validation
    
    @staticmethod
    def hash_secret(secret: str, salt: Optional[str] = None) -> tuple[str, str]:
        """Hash a secret with salt"""
        if not salt:
            salt = secrets.token_hex(16)
        
        # Use PBKDF2 for key derivation
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt.encode(),
            iterations=100000,
        )
        
        key = kdf.derive(secret.encode())
        hash_hex = base64.urlsafe_b64encode(key).decode()
        
        return hash_hex, salt
    
    @staticmethod
    def verify_secret_hash(secret: str, hash_value: str, salt: str) -> bool:
        """Verify a secret against its hash"""
        try:
            computed_hash, _ = SecretsManager.hash_secret(secret, salt)
            return computed_hash == hash_value
        except Exception as e:
            logger.error(f"Failed to verify secret hash: {e}")
            return False

class ConfigValidator:
    """Validates configuration and secrets"""
    
    @staticmethod
    def validate_production_config(config: Dict[str, Any]) -> Dict[str, Any]:
        """Validate production configuration"""
        errors = []
        warnings = []
        
        # Required environment variables
        required_vars = [
            "OPENAI_API_KEY",
            "SUPABASE_URL", 
            "SUPABASE_KEY",
            "SUPABASE_SERVICE_KEY",
            "SECRET_KEY"
        ]
        
        for var in required_vars:
            if not config.get(var):
                errors.append(f"Missing required environment variable: {var}")
        
        # Validate secret key
        if config.get("SECRET_KEY"):
            validation = SecretsManager.validate_secret_strength(config["SECRET_KEY"])
            if not validation["valid"]:
                errors.extend([f"SECRET_KEY: {issue}" for issue in validation["issues"]])
        
        # Validate URLs
        if config.get("SUPABASE_URL") and not config["SUPABASE_URL"].startswith("https://"):
            errors.append("SUPABASE_URL must use HTTPS")
        
        # Validate API keys
        if config.get("OPENAI_API_KEY") and not config["OPENAI_API_KEY"].startswith("sk-"):
            errors.append("Invalid OpenAI API key format")
        
        # Production-specific checks
        if config.get("ENVIRONMENT") == "production":
            if config.get("DEBUG", "").lower() == "true":
                errors.append("DEBUG must be false in production")
            
            if "localhost" in config.get("REDIS_URL", ""):
                warnings.append("Using localhost Redis in production")
            
            # Check CORS origins
            cors_origins = config.get("CORS_ORIGINS", "").split(",")
            for origin in cors_origins:
                if "localhost" in origin:
                    warnings.append(f"Localhost CORS origin in production: {origin}")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings
        }
    
    @staticmethod
    def mask_sensitive_config(config: Dict[str, Any]) -> Dict[str, Any]:
        """Mask sensitive values in configuration for logging"""
        masked_config = config.copy()
        
        sensitive_keys = [
            "SECRET_KEY",
            "OPENAI_API_KEY",
            "SUPABASE_KEY",
            "SUPABASE_SERVICE_KEY",
            "AZURE_CLIENT_SECRET",
            "REDIS_PASSWORD",
            "MASTER_KEY"
        ]
        
        for key in sensitive_keys:
            if key in masked_config and masked_config[key]:
                value = masked_config[key]
                if len(value) > 8:
                    masked_config[key] = value[:4] + "*" * (len(value) - 8) + value[-4:]
                else:
                    masked_config[key] = "*" * len(value)
        
        return masked_config

def generate_env_template() -> str:
    """Generate a complete .env template with secure defaults"""
    template = f"""# Environment Configuration
ENVIRONMENT=development
DEBUG=true

# AI/ML Configuration
LLM_MODEL=gpt-4-turbo
TOKENIZER_MODEL=gpt-4o-mini
EMBEDDING_MODEL=text-embedding-3-small

# External API Keys (REQUIRED)
OPENAI_API_KEY=sk-your-openai-api-key-here

# Database Configuration (REQUIRED)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-supabase-anon-key
SUPABASE_SERVICE_KEY=your-supabase-service-key

# Security Configuration (REQUIRED)
SECRET_KEY={SecretsManager.generate_secret_key()}
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

# Master key for additional encryption (Optional)
MASTER_KEY={SecretsManager.generate_secret_key(64)}

# CORS Configuration
CORS_ORIGINS=http://localhost:3000,http://localhost:5173

# OAuth 2.0 / Azure AD (Optional)
AZURE_CLIENT_ID=your-azure-client-id
AZURE_CLIENT_SECRET=your-azure-client-secret
AZURE_TENANT_ID=your-azure-tenant-id

# Rate Limiting
RATE_LIMIT_REQUESTS=100
RATE_LIMIT_WINDOW=3600

# Redis Configuration
REDIS_URL=redis://localhost:6379
REDIS_PASSWORD=your-redis-password
REDIS_DB=0

# Audit and Logging
ENABLE_AUDIT_LOGGING=true
AUDIT_LOG_LEVEL=INFO
LOG_LEVEL=INFO

# Processing Limits
MAX_REPORT_GENERATION_TIME=300
MAX_FILE_SIZE=52428800
MAX_QUERY_LENGTH=10000

# Security Settings
BCRYPT_ROUNDS=12
SESSION_TIMEOUT=3600
MAX_LOGIN_ATTEMPTS=5
LOCKOUT_DURATION=900

# Monitoring
HEALTH_CHECK_INTERVAL=30
METRICS_ENABLED=true
"""
    return template

if __name__ == "__main__":
    # Generate a new .env file with secure defaults
    print("Generating secure .env template...")
    template = generate_env_template()
    
    with open(".env.generated", "w") as f:
        f.write(template)
    
    print("✅ Secure .env template generated as '.env.generated'")
    print("⚠️  Remember to:")
    print("   1. Rename to '.env' and update with actual values")
    print("   2. Never commit .env to version control")
    print("   3. Use different secrets for each environment")