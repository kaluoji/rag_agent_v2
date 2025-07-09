#!/usr/bin/env python3
"""
Simplified production setup script for RAG Agent.
This version has minimal dependencies for basic setup.
"""

import os
import sys
import logging
import argparse
import secrets
import time
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def generate_secret_key(length=32):
    """Generate a cryptographically secure secret key"""
    return secrets.token_urlsafe(length)

def setup_directories():
    """Create required directories for production"""
    logger.info("Setting up production directories...")
    
    # Get base directory
    base_dir = Path(__file__).parent.parent.parent
    
    directories = [
        base_dir / "output" / "reports",
        base_dir / "uploads",
        base_dir / "logs",
        base_dir / "static",
        base_dir / "backend" / "agents" / "templates"
    ]
    
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
        logger.info(f"Created directory: {directory}")
    
    logger.info("✅ Directories setup complete")

def generate_secure_env():
    """Generate secure environment file"""
    logger.info("Generating secure environment configuration...")
    
    # Generate secure secrets
    secret_key = generate_secret_key(64)
    master_key = generate_secret_key(64)
    
    env_content = f"""# Environment Configuration
ENVIRONMENT=development
DEBUG=true

# AI/ML Configuration
LLM_MODEL=gpt-4-turbo
TOKENIZER_MODEL=gpt-4o-mini
EMBEDDING_MODEL=text-embedding-3-small

# External API Keys (Required for full functionality)
OPENAI_API_KEY=sk-your-openai-api-key-here

# Database Configuration (Required for full functionality)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-supabase-anon-key
SUPABASE_SERVICE_KEY=your-supabase-service-key

# Security Configuration
SECRET_KEY={secret_key}
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

# Master key for additional encryption
MASTER_KEY={master_key}

# CORS Configuration
CORS_ORIGINS=http://localhost:3000,http://localhost:5173,http://localhost:8000

# OAuth 2.0 / Azure AD (Optional)
AZURE_CLIENT_ID=
AZURE_CLIENT_SECRET=
AZURE_TENANT_ID=
AZURE_AUTHORITY=https://login.microsoftonline.com

# Rate Limiting
RATE_LIMIT_REQUESTS=100
RATE_LIMIT_WINDOW=3600

# Redis Configuration
REDIS_URL=redis://localhost:6379
REDIS_PASSWORD=
REDIS_DB=0

# Audit and Logging
ENABLE_AUDIT_LOGGING=true
AUDIT_LOG_LEVEL=INFO
LOG_LEVEL=INFO

# File Storage
REPORTS_DIR=
TEMPLATES_DIR=
STATIC_DIR=
UPLOAD_DIR=

# Processing Limits
MAX_REPORT_GENERATION_TIME=300
MAX_FILE_SIZE=52428800
MAX_QUERY_LENGTH=10000

# Security Settings
BCRYPT_ROUNDS=12
SESSION_TIMEOUT=3600
MAX_LOGIN_ATTEMPTS=5
LOCKOUT_DURATION=900

# Database Pool Settings
DB_POOL_SIZE=10
DB_MAX_OVERFLOW=20

# Monitoring and Health
HEALTH_CHECK_INTERVAL=30
METRICS_ENABLED=true
"""
    
    env_file = Path(__file__).parent.parent / ".env.secure"
    with open(env_file, 'w') as f:
        f.write(env_content)
    
    logger.info(f"✅ Secure environment file created: {env_file}")
    logger.info(f"✅ Generated SECRET_KEY: {secret_key[:8]}...{secret_key[-8:]} (length: {len(secret_key)})")
    logger.info(f"✅ Generated MASTER_KEY: {master_key[:8]}...{master_key[-8:]} (length: {len(master_key)})")
    
    return env_file

def validate_basic_config():
    """Basic configuration validation"""
    logger.info("Running basic configuration validation...")
    
    base_dir = Path(__file__).parent.parent.parent
    
    # Check for required files
    required_files = [
        base_dir / "backend" / "requirements.txt",
        base_dir / "backend" / "app" / "main.py",
        base_dir / "backend" / "app" / "core" / "config.py"
    ]
    
    missing_files = []
    for file_path in required_files:
        if not file_path.exists():
            missing_files.append(str(file_path))
        else:
            logger.info(f"✅ Found required file: {file_path}")
    
    if missing_files:
        logger.error(f"❌ Missing required files: {missing_files}")
        return False
    
    # Check directory structure
    required_dirs = [
        base_dir / "backend" / "app",
        base_dir / "backend" / "agents",
        base_dir / "backend" / "scripts"
    ]
    
    for dir_path in required_dirs:
        if dir_path.exists():
            logger.info(f"✅ Found required directory: {dir_path}")
        else:
            logger.error(f"❌ Missing required directory: {dir_path}")
            return False
    
    logger.info("✅ Basic configuration validation passed")
    return True

def setup_logging_config():
    """Setup logging configuration"""
    logger.info("Setting up logging configuration...")
    
    log_dir = Path(__file__).parent.parent.parent / "logs"
    log_dir.mkdir(exist_ok=True)
    
    # Create a simple logging configuration
    logging_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
            }
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "level": "INFO",
                "formatter": "standard"
            },
            "file": {
                "class": "logging.FileHandler",
                "level": "INFO",
                "formatter": "standard",
                "filename": str(log_dir / "app.log")
            }
        },
        "loggers": {
            "": {
                "handlers": ["console", "file"],
                "level": "INFO",
                "propagate": False
            }
        }
    }
    
    logger.info(f"✅ Logging directory created: {log_dir}")
    return True

def run_security_checks():
    """Run basic security checks"""
    logger.info("Running basic security checks...")
    
    checks = []
    
    # Check for .env file
    env_file = Path(__file__).parent.parent / ".env"
    if env_file.exists():
        checks.append("✅ .env file exists")
        
        # Check file permissions
        stat = env_file.stat()
        if stat.st_mode & 0o044:  # Read permission for group/others
            checks.append("❌ .env file is readable by others")
        else:
            checks.append("✅ .env file has secure permissions")
    else:
        checks.append("❌ .env file not found")
    
    # Check for required directories
    base_dir = Path(__file__).parent.parent.parent
    security_dirs = ["logs", "uploads", "static"]
    
    for dir_name in security_dirs:
        dir_path = base_dir / dir_name
        if dir_path.exists():
            checks.append(f"✅ {dir_name} directory exists")
        else:
            checks.append(f"❌ {dir_name} directory missing")
    
    # Display results
    for check in checks:
        if check.startswith("❌"):
            logger.error(check)
        else:
            logger.info(check)
    
    failed_checks = [check for check in checks if check.startswith("❌")]
    
    if failed_checks:
        logger.error(f"❌ {len(failed_checks)} security checks failed")
        return False
    else:
        logger.info("✅ All basic security checks passed")
        return True

def main():
    """Main setup function"""
    parser = argparse.ArgumentParser(description="Setup RAG Agent for production (simplified)")
    parser.add_argument("--validate-only", action="store_true", help="Only validate configuration")
    parser.add_argument("--skip-security", action="store_true", help="Skip security checks")
    
    args = parser.parse_args()
    
    logger.info("🚀 Starting simplified production setup for RAG Agent")
    
    success = True
    
    # Basic validation
    if not validate_basic_config():
        success = False
    
    if args.validate_only:
        sys.exit(0 if success else 1)
    
    # Setup directories
    setup_directories()
    
    # Generate secure environment
    env_file = generate_secure_env()
    
    # Setup logging
    setup_logging_config()
    
    # Run security checks
    if not args.skip_security:
        if not run_security_checks():
            success = False
    
    if success:
        logger.info("🎉 Simplified production setup completed successfully!")
        logger.info("📋 Next steps:")
        logger.info(f"   1. Copy {env_file} to .env and update with actual values")
        logger.info("   2. Install dependencies: pip install -r requirements.txt")
        logger.info("   3. Update OPENAI_API_KEY with your actual key")
        logger.info("   4. Update SUPABASE_URL and keys with your actual values")
        logger.info("   5. Run the application to test: python -m app.main")
        logger.info("   6. For production: set ENVIRONMENT=production and DEBUG=false")
    else:
        logger.error("❌ Setup completed with errors")
        sys.exit(1)

if __name__ == "__main__":
    main()