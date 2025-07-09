#!/usr/bin/env python3
"""
Interactive credential setup script for RAG Agent production.
Helps configure API keys and database credentials securely.
"""

import os
import sys
import logging
import getpass
import re
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class CredentialManager:
    """Manages secure credential configuration"""
    
    def __init__(self):
        self.env_file = Path("backend/.env.production")
        self.config = {}
        
    def load_current_config(self):
        """Load current configuration"""
        if self.env_file.exists():
            with open(self.env_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, value = line.split('=', 1)
                        self.config[key.strip()] = value.strip()
            logger.info(f"Loaded {len(self.config)} configuration variables")
        else:
            logger.error("Production environment file not found!")
            return False
        return True
    
    def validate_openai_key(self, key):
        """Validate OpenAI API key format"""
        if not key:
            return False, "API key cannot be empty"
        if not key.startswith('sk-'):
            return False, "OpenAI API key must start with 'sk-'"
        if len(key) < 40:
            return False, "OpenAI API key seems too short"
        return True, "Valid format"
    
    def validate_supabase_url(self, url):
        """Validate Supabase URL format"""
        if not url:
            return False, "URL cannot be empty"
        if not url.startswith('https://'):
            return False, "Supabase URL must use HTTPS"
        if not re.match(r'https://[a-zA-Z0-9-]+\.supabase\.co', url):
            return False, "URL should match pattern: https://project.supabase.co"
        return True, "Valid format"
    
    def validate_supabase_key(self, key):
        """Validate Supabase key format"""
        if not key:
            return False, "Key cannot be empty"
        if len(key) < 100:
            return False, "Supabase key seems too short"
        return True, "Valid format"
    
    def setup_openai_credentials(self):
        """Setup OpenAI credentials"""
        logger.info("🔑 Setting up OpenAI credentials...")
        
        current_key = self.config.get('OPENAI_API_KEY', '')
        if current_key and not current_key.startswith('sk-test'):
            logger.info(f"Current OpenAI key: {current_key[:8]}...{current_key[-8:]}")
            use_current = input("Keep current OpenAI API key? (y/n): ").lower().strip()
            if use_current == 'y':
                return True
        
        while True:
            print("\\n📝 Enter your OpenAI API key:")
            print("   - Get it from: https://platform.openai.com/api-keys")
            print("   - Format: sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx")
            
            api_key = getpass.getpass("OpenAI API Key: ").strip()
            
            if not api_key:
                print("❌ API key cannot be empty. Please try again.")
                continue
                
            valid, message = self.validate_openai_key(api_key)
            if valid:
                self.config['OPENAI_API_KEY'] = api_key
                logger.info("✅ OpenAI API key configured successfully")
                return True
            else:
                print(f"❌ Invalid API key: {message}")
                retry = input("Try again? (y/n): ").lower().strip()
                if retry != 'y':
                    return False
    
    def setup_supabase_credentials(self):
        """Setup Supabase credentials"""
        logger.info("🗄️  Setting up Supabase credentials...")
        
        current_url = self.config.get('SUPABASE_URL', '')
        if current_url and not current_url.startswith('https://test-project'):
            logger.info(f"Current Supabase URL: {current_url}")
            use_current = input("Keep current Supabase credentials? (y/n): ").lower().strip()
            if use_current == 'y':
                return True
        
        print("\\n📝 Enter your Supabase project details:")
        print("   - Get them from: https://app.supabase.com/project/[your-project]/settings/api")
        
        # Supabase URL
        while True:
            url = input("Supabase URL (https://your-project.supabase.co): ").strip()
            valid, message = self.validate_supabase_url(url)
            if valid:
                self.config['SUPABASE_URL'] = url
                break
            else:
                print(f"❌ Invalid URL: {message}")
        
        # Supabase Anon Key
        while True:
            anon_key = getpass.getpass("Supabase Anon Key: ").strip()
            valid, message = self.validate_supabase_key(anon_key)
            if valid:
                self.config['SUPABASE_KEY'] = anon_key
                break
            else:
                print(f"❌ Invalid key: {message}")
        
        # Supabase Service Key
        while True:
            service_key = getpass.getpass("Supabase Service Key: ").strip()
            valid, message = self.validate_supabase_key(service_key)
            if valid:
                self.config['SUPABASE_SERVICE_KEY'] = service_key
                break
            else:
                print(f"❌ Invalid key: {message}")
        
        logger.info("✅ Supabase credentials configured successfully")
        return True
    
    def setup_redis_credentials(self):
        """Setup Redis credentials"""
        logger.info("🔄 Setting up Redis credentials...")
        
        current_url = self.config.get('REDIS_URL', '')
        logger.info(f"Current Redis URL: {current_url}")
        
        print("\\n📝 Redis Configuration Options:")
        print("   1. Use local Redis (redis://localhost:6379)")
        print("   2. Use production Redis URL")
        print("   3. Keep current configuration")
        
        choice = input("Choose option (1/2/3): ").strip()
        
        if choice == '1':
            self.config['REDIS_URL'] = 'redis://localhost:6379'
            self.config['REDIS_PASSWORD'] = ''
            logger.info("✅ Configured for local Redis")
        elif choice == '2':
            redis_url = input("Enter Redis URL (redis://host:port): ").strip()
            redis_password = getpass.getpass("Redis password (optional): ").strip()
            
            self.config['REDIS_URL'] = redis_url
            self.config['REDIS_PASSWORD'] = redis_password
            logger.info("✅ Production Redis configured")
        else:
            logger.info("✅ Keeping current Redis configuration")
        
        return True
    
    def setup_additional_config(self):
        """Setup additional configuration"""
        logger.info("⚙️  Additional configuration...")
        
        # CORS Origins
        current_cors = self.config.get('CORS_ORIGINS', '')
        logger.info(f"Current CORS origins: {current_cors}")
        
        cors_update = input("Update CORS origins? (y/n): ").lower().strip()
        if cors_update == 'y':
            print("Enter CORS origins (comma-separated):")
            print("Example: https://app.yourdomain.com,https://admin.yourdomain.com")
            new_cors = input("CORS Origins: ").strip()
            if new_cors:
                self.config['CORS_ORIGINS'] = new_cors
                logger.info("✅ CORS origins updated")
        
        return True
    
    def save_configuration(self):
        """Save updated configuration"""
        logger.info("💾 Saving configuration...")
        
        # Create backup
        backup_file = Path(f"{self.env_file}.backup")
        if self.env_file.exists():
            import shutil
            shutil.copy2(self.env_file, backup_file)
            logger.info(f"Backup created: {backup_file}")
        
        # Write new configuration
        with open(self.env_file, 'w') as f:
            f.write("# Environment Configuration\\n")
            f.write("ENVIRONMENT=production\\n")
            f.write("DEBUG=false\\n\\n")
            
            # AI/ML Configuration
            f.write("# AI/ML Configuration\\n")
            for key in ['LLM_MODEL', 'TOKENIZER_MODEL', 'EMBEDDING_MODEL']:
                if key in self.config:
                    f.write(f"{key}={self.config[key]}\\n")
            f.write("\\n")
            
            # External API Keys
            f.write("# External API Keys\\n")
            f.write(f"OPENAI_API_KEY={self.config.get('OPENAI_API_KEY', '')}\\n\\n")
            
            # Database Configuration
            f.write("# Database Configuration\\n")
            for key in ['SUPABASE_URL', 'SUPABASE_KEY', 'SUPABASE_SERVICE_KEY']:
                f.write(f"{key}={self.config.get(key, '')}\\n")
            f.write("\\n")
            
            # Security Configuration
            f.write("# Security Configuration\\n")
            for key in ['SECRET_KEY', 'ALGORITHM', 'ACCESS_TOKEN_EXPIRE_MINUTES', 'REFRESH_TOKEN_EXPIRE_DAYS', 'MASTER_KEY']:
                if key in self.config:
                    f.write(f"{key}={self.config[key]}\\n")
            f.write("\\n")
            
            # CORS Configuration
            f.write("# CORS Configuration\\n")
            f.write(f"CORS_ORIGINS={self.config.get('CORS_ORIGINS', '')}\\n\\n")
            
            # Redis Configuration
            f.write("# Redis Configuration\\n")
            for key in ['REDIS_URL', 'REDIS_PASSWORD', 'REDIS_DB']:
                if key in self.config:
                    f.write(f"{key}={self.config[key]}\\n")
            f.write("\\n")
            
            # Write remaining configuration
            remaining_sections = {
                'OAuth 2.0 / Azure AD': ['AZURE_CLIENT_ID', 'AZURE_CLIENT_SECRET', 'AZURE_TENANT_ID', 'AZURE_AUTHORITY'],
                'Rate Limiting': ['RATE_LIMIT_REQUESTS', 'RATE_LIMIT_WINDOW'],
                'Audit and Logging': ['ENABLE_AUDIT_LOGGING', 'AUDIT_LOG_LEVEL', 'LOG_LEVEL'],
                'File Storage': ['REPORTS_DIR', 'TEMPLATES_DIR', 'STATIC_DIR', 'UPLOAD_DIR'],
                'Processing Limits': ['MAX_REPORT_GENERATION_TIME', 'MAX_FILE_SIZE', 'MAX_QUERY_LENGTH'],
                'Security Settings': ['BCRYPT_ROUNDS', 'SESSION_TIMEOUT', 'MAX_LOGIN_ATTEMPTS', 'LOCKOUT_DURATION'],
                'Database Pool Settings': ['DB_POOL_SIZE', 'DB_MAX_OVERFLOW'],
                'Monitoring and Health': ['HEALTH_CHECK_INTERVAL', 'METRICS_ENABLED']
            }
            
            for section, keys in remaining_sections.items():
                f.write(f"# {section}\\n")
                for key in keys:
                    if key in self.config:
                        f.write(f"{key}={self.config[key]}\\n")
                f.write("\\n")
        
        # Set secure permissions
        os.chmod(self.env_file, 0o600)
        logger.info("✅ Configuration saved with secure permissions")
        
        return True
    
    def run_setup(self):
        """Run complete credential setup"""
        logger.info("🚀 Starting credential setup for RAG Agent production...")
        
        if not self.load_current_config():
            return False
        
        print("\\n" + "="*60)
        print("   RAG AGENT V2 - PRODUCTION CREDENTIAL SETUP")
        print("="*60)
        print("\\nThis script will help you configure production credentials securely.")
        print("All credentials will be validated and stored with proper permissions.\\n")
        
        try:
            # Setup each credential type
            if not self.setup_openai_credentials():
                logger.error("Failed to setup OpenAI credentials")
                return False
            
            if not self.setup_supabase_credentials():
                logger.error("Failed to setup Supabase credentials")
                return False
            
            if not self.setup_redis_credentials():
                logger.error("Failed to setup Redis credentials")
                return False
            
            if not self.setup_additional_config():
                logger.error("Failed to setup additional configuration")
                return False
            
            if not self.save_configuration():
                logger.error("Failed to save configuration")
                return False
            
            print("\\n" + "="*60)
            print("🎉 CREDENTIAL SETUP COMPLETED SUCCESSFULLY!")
            print("="*60)
            print("\\n✅ All credentials have been configured and validated")
            print("✅ Configuration saved with secure permissions (600)")
            print("✅ Backup created for safety")
            print("\\n📋 Next steps:")
            print("   1. Validate configuration: python3 scripts/validate_config_standalone.py --production")
            print("   2. Test connections to external services")
            print("   3. Run security tests")
            print("   4. Deploy to production")
            
            return True
            
        except KeyboardInterrupt:
            print("\\n\\n❌ Setup interrupted by user")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during setup: {e}")
            return False

def main():
    """Main setup function"""
    manager = CredentialManager()
    success = manager.run_setup()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())