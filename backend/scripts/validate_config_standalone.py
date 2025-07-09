#!/usr/bin/env python3
"""
Standalone configuration validation script.
Does not require external dependencies.
"""

import os
import sys
import logging
import re
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class ConfigValidator:
    """Standalone configuration validator"""
    
    def __init__(self, env_file_path):
        self.env_file_path = Path(env_file_path)
        self.config = {}
        self.errors = []
        self.warnings = []
        
    def load_env_file(self):
        """Load environment file"""
        if not self.env_file_path.exists():
            self.errors.append(f"Environment file not found: {self.env_file_path}")
            return False
        
        try:
            with open(self.env_file_path, 'r') as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if line and not line.startswith('#'):
                        if '=' in line:
                            key, value = line.split('=', 1)
                            self.config[key.strip()] = value.strip()
                        else:
                            self.warnings.append(f"Line {line_num}: Invalid format: {line}")
            
            logger.info(f"Loaded {len(self.config)} configuration variables")
            return True
            
        except Exception as e:
            self.errors.append(f"Failed to load environment file: {e}")
            return False
    
    def validate_required_variables(self):
        """Validate required environment variables"""
        required_vars = [
            'ENVIRONMENT',
            'SECRET_KEY',
            'OPENAI_API_KEY',
            'SUPABASE_URL',
            'SUPABASE_KEY',
            'SUPABASE_SERVICE_KEY'
        ]
        
        for var in required_vars:
            if var not in self.config or not self.config[var]:
                self.errors.append(f"Missing required variable: {var}")
            elif self.config[var] in ['your-openai-api-key-here', 'your-project.supabase.co', 'your-supabase-anon-key']:
                self.errors.append(f"Variable {var} has default/placeholder value")
    
    def validate_secret_key(self):
        """Validate SECRET_KEY strength"""
        secret_key = self.config.get('SECRET_KEY', '')
        
        if len(secret_key) < 32:
            self.errors.append("SECRET_KEY must be at least 32 characters long")
        
        if secret_key == 'your-super-secret-key-change-in-production':
            self.errors.append("SECRET_KEY must be changed from default value")
        
        # Check character variety
        has_upper = any(c.isupper() for c in secret_key)
        has_lower = any(c.islower() for c in secret_key)
        has_digit = any(c.isdigit() for c in secret_key)
        has_special = any(c in '-_+=' for c in secret_key)
        
        variety_count = sum([has_upper, has_lower, has_digit, has_special])
        if variety_count < 2:
            self.warnings.append("SECRET_KEY should have more character variety")
    
    def validate_urls(self):
        """Validate URL configurations"""
        url_vars = ['SUPABASE_URL', 'AZURE_AUTHORITY']
        
        for var in url_vars:
            if var in self.config and self.config[var]:
                url = self.config[var]
                if not url.startswith('https://'):
                    self.errors.append(f"{var} must use HTTPS")
    
    def validate_api_keys(self):
        """Validate API key formats"""
        openai_key = self.config.get('OPENAI_API_KEY', '')
        if openai_key and not openai_key.startswith('sk-'):
            self.errors.append("OPENAI_API_KEY must start with 'sk-'")
    
    def validate_production_config(self):
        """Validate production-specific settings"""
        environment = self.config.get('ENVIRONMENT', '')
        
        if environment == 'production':
            debug = self.config.get('DEBUG', '').lower()
            if debug == 'true':
                self.errors.append("DEBUG must be false in production")
            
            # Check CORS origins
            cors_origins = self.config.get('CORS_ORIGINS', '')
            if 'localhost' in cors_origins:
                self.warnings.append("Localhost CORS origins detected in production")
            
            # Check Redis URL
            redis_url = self.config.get('REDIS_URL', '')
            if 'localhost' in redis_url:
                self.warnings.append("Localhost Redis URL in production")
    
    def validate_numeric_values(self):
        """Validate numeric configuration values"""
        numeric_vars = {
            'ACCESS_TOKEN_EXPIRE_MINUTES': (1, 1440),  # 1 minute to 24 hours
            'REFRESH_TOKEN_EXPIRE_DAYS': (1, 30),      # 1 to 30 days
            'RATE_LIMIT_REQUESTS': (1, 10000),         # 1 to 10k requests
            'RATE_LIMIT_WINDOW': (60, 86400),          # 1 minute to 24 hours
            'MAX_FILE_SIZE': (1024, 1073741824),       # 1KB to 1GB
            'BCRYPT_ROUNDS': (10, 16),                 # 10 to 16 rounds
            'SESSION_TIMEOUT': (300, 86400),           # 5 minutes to 24 hours
        }
        
        for var, (min_val, max_val) in numeric_vars.items():
            if var in self.config:
                try:
                    value = int(self.config[var])
                    if not (min_val <= value <= max_val):
                        self.warnings.append(f"{var} value {value} outside recommended range {min_val}-{max_val}")
                except ValueError:
                    self.errors.append(f"{var} must be a valid integer")
    
    def run_validation(self):
        """Run all validations"""
        logger.info("Starting configuration validation...")
        
        if not self.load_env_file():
            return False
        
        self.validate_required_variables()
        self.validate_secret_key()
        self.validate_urls()
        self.validate_api_keys()
        self.validate_production_config()
        self.validate_numeric_values()
        
        # Report results
        if self.errors:
            logger.error(f"❌ {len(self.errors)} validation errors:")
            for error in self.errors:
                logger.error(f"  - {error}")
        
        if self.warnings:
            logger.warning(f"⚠️  {len(self.warnings)} validation warnings:")
            for warning in self.warnings:
                logger.warning(f"  - {warning}")
        
        if not self.errors and not self.warnings:
            logger.info("✅ All configuration validations passed!")
            return True
        elif not self.errors:
            logger.info("✅ Configuration validation passed with warnings")
            return True
        else:
            logger.error("❌ Configuration validation failed")
            return False

def main():
    """Main validation function"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Validate RAG Agent configuration")
    parser.add_argument("--env-file", default=".env", help="Environment file to validate")
    parser.add_argument("--production", action="store_true", help="Validate as production config")
    
    args = parser.parse_args()
    
    # Determine which file to validate
    env_file = args.env_file
    if args.production and os.path.exists(".env.production"):
        env_file = ".env.production"
    
    validator = ConfigValidator(env_file)
    success = validator.run_validation()
    
    if success:
        logger.info("🎉 Configuration validation completed successfully!")
        return 0
    else:
        logger.error("❌ Configuration validation failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())