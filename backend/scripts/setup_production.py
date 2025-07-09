#!/usr/bin/env python3
"""
Production setup script for RAG Agent.
Validates configuration, generates secrets, and prepares the environment for production deployment.
"""

import os
import sys
import logging
import argparse
from pathlib import Path

# Add the backend directory to the Python path
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from app.core.config import Settings
from app.core.secrets import SecretsManager, ConfigValidator, generate_env_template

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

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

def generate_secrets():
    """Generate secure secrets for production"""
    logger.info("Generating production secrets...")
    
    secrets = {
        "SECRET_KEY": SecretsManager.generate_secret_key(64),
        "MASTER_KEY": SecretsManager.generate_secret_key(64),
        "API_KEY": SecretsManager.generate_api_key("prod", 32)
    }
    
    logger.info("✅ Secrets generated:")
    for key, value in secrets.items():
        logger.info(f"  {key}: {value[:8]}...{value[-8:]} (length: {len(value)})")
    
    return secrets

def validate_environment():
    """Validate production environment configuration"""
    logger.info("Validating production environment...")
    
    try:
        # Load current configuration
        settings = Settings()
        
        # Convert to dict for validation
        config_dict = {
            "ENVIRONMENT": settings.ENVIRONMENT,
            "DEBUG": str(settings.DEBUG).lower(),
            "OPENAI_API_KEY": settings.openai_api_key,
            "SUPABASE_URL": settings.supabase_url,
            "SUPABASE_KEY": settings.supabase_key,
            "SUPABASE_SERVICE_KEY": settings.supabase_service_key,
            "SECRET_KEY": settings.SECRET_KEY,
            "REDIS_URL": settings.REDIS_URL,
            "CORS_ORIGINS": ",".join(settings.CORS_ORIGINS)
        }
        
        # Validate configuration
        validation_result = ConfigValidator.validate_production_config(config_dict)
        
        if validation_result["valid"]:
            logger.info("✅ Configuration validation passed")
            if validation_result["warnings"]:
                logger.warning("⚠️  Warnings found:")
                for warning in validation_result["warnings"]:
                    logger.warning(f"  - {warning}")
        else:
            logger.error("❌ Configuration validation failed:")
            for error in validation_result["errors"]:
                logger.error(f"  - {error}")
            return False
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Configuration validation failed: {e}")
        return False

def setup_logging():
    """Setup production logging configuration"""
    logger.info("Setting up production logging...")
    
    log_dir = Path(__file__).parent.parent.parent / "logs"
    log_dir.mkdir(exist_ok=True)
    
    # Create logging configuration
    logging_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
            },
            "detailed": {
                "format": "%(asctime)s [%(levelname)s] %(name)s:%(lineno)d: %(message)s"
            }
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "level": "INFO",
                "formatter": "standard",
                "stream": "ext://sys.stdout"
            },
            "file": {
                "class": "logging.handlers.RotatingFileHandler",
                "level": "INFO",
                "formatter": "detailed",
                "filename": str(log_dir / "app.log"),
                "maxBytes": 10485760,  # 10MB
                "backupCount": 5
            },
            "error_file": {
                "class": "logging.handlers.RotatingFileHandler",
                "level": "ERROR",
                "formatter": "detailed",
                "filename": str(log_dir / "errors.log"),
                "maxBytes": 10485760,  # 10MB
                "backupCount": 5
            },
            "audit_file": {
                "class": "logging.handlers.RotatingFileHandler",
                "level": "INFO",
                "formatter": "detailed",
                "filename": str(log_dir / "audit.log"),
                "maxBytes": 10485760,  # 10MB
                "backupCount": 10
            }
        },
        "loggers": {
            "": {
                "handlers": ["console", "file"],
                "level": "INFO",
                "propagate": False
            },
            "app": {
                "handlers": ["console", "file", "error_file"],
                "level": "INFO",
                "propagate": False
            },
            "audit": {
                "handlers": ["audit_file"],
                "level": "INFO",
                "propagate": False
            }
        }
    }
    
    # Write logging configuration
    import json
    config_file = log_dir / "logging.json"
    with open(config_file, 'w') as f:
        json.dump(logging_config, f, indent=2)
    
    logger.info(f"✅ Logging configuration created: {config_file}")

def create_production_env():
    """Create production environment file"""
    logger.info("Creating production environment file...")
    
    env_file = Path(__file__).parent.parent / ".env.production"
    
    # Generate template with secure secrets
    template = generate_env_template()
    
    # Modify for production
    production_template = template.replace(
        "ENVIRONMENT=development",
        "ENVIRONMENT=production"
    ).replace(
        "DEBUG=true",
        "DEBUG=false"
    ).replace(
        "CORS_ORIGINS=http://localhost:3000,http://localhost:5173",
        "CORS_ORIGINS=https://yourdomain.com"
    ).replace(
        "REDIS_URL=redis://localhost:6379",
        "REDIS_URL=redis://production-redis:6379"
    )
    
    with open(env_file, 'w') as f:
        f.write(production_template)
    
    logger.info(f"✅ Production environment template created: {env_file}")
    logger.warning("⚠️  Remember to update with actual production values!")

def run_security_checks():
    """Run security checks"""
    logger.info("Running security checks...")
    
    checks = []
    
    # Check file permissions
    sensitive_files = [
        ".env",
        ".env.production",
        "logs/",
        "uploads/"
    ]
    
    base_dir = Path(__file__).parent.parent.parent
    
    for file_path in sensitive_files:
        full_path = base_dir / file_path
        if full_path.exists():
            stat = full_path.stat()
            # Check if file is readable by others
            if stat.st_mode & 0o044:  # Read permission for group/others
                checks.append(f"❌ {file_path} is readable by others")
            else:
                checks.append(f"✅ {file_path} has secure permissions")
    
    # Check environment variables
    critical_env_vars = [
        "OPENAI_API_KEY",
        "SUPABASE_URL",
        "SUPABASE_KEY",
        "SUPABASE_SERVICE_KEY",
        "SECRET_KEY"
    ]
    
    for var in critical_env_vars:
        if os.environ.get(var):
            checks.append(f"✅ {var} is set")
        else:
            checks.append(f"❌ {var} is not set")
    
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
        logger.info("✅ All security checks passed")
        return True

def main():
    """Main setup function"""
    parser = argparse.ArgumentParser(description="Setup RAG Agent for production")
    parser.add_argument("--validate-only", action="store_true", help="Only validate configuration")
    parser.add_argument("--skip-secrets", action="store_true", help="Skip secret generation")
    parser.add_argument("--skip-security", action="store_true", help="Skip security checks")
    
    args = parser.parse_args()
    
    logger.info("🚀 Starting production setup for RAG Agent")
    
    success = True
    
    # Validate environment
    if not validate_environment():
        success = False
    
    if args.validate_only:
        sys.exit(0 if success else 1)
    
    # Setup directories
    setup_directories()
    
    # Generate secrets
    if not args.skip_secrets:
        secrets = generate_secrets()
        create_production_env()
    
    # Setup logging
    setup_logging()
    
    # Run security checks
    if not args.skip_security:
        if not run_security_checks():
            success = False
    
    if success:
        logger.info("🎉 Production setup completed successfully!")
        logger.info("📋 Next steps:")
        logger.info("   1. Update .env.production with actual values")
        logger.info("   2. Set proper file permissions (chmod 600 .env.production)")
        logger.info("   3. Configure external services (Redis, monitoring)")
        logger.info("   4. Run final validation before deployment")
        logger.info("   5. Setup backup and monitoring procedures")
    else:
        logger.error("❌ Production setup completed with errors")
        sys.exit(1)

if __name__ == "__main__":
    main()