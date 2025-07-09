#!/usr/bin/env python3
"""
Simplified security tests for RAG Agent.
These tests don't require external dependencies.
"""

import os
import sys
import logging
import secrets
from pathlib import Path

# Add the backend directory to the Python path
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class SimpleSecurityTests:
    """Simple security tests without external dependencies"""
    
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.base_dir = Path(__file__).parent.parent.parent
    
    def log_test(self, test_name, passed, message=""):
        """Log test results"""
        if passed:
            self.passed += 1
            logger.info(f"✅ {test_name}: PASSED {message}")
        else:
            self.failed += 1
            logger.error(f"❌ {test_name}: FAILED {message}")
    
    def test_secret_generation(self):
        """Test secret generation functionality"""
        logger.info("Testing secret generation...")
        
        # Test basic secret generation
        secret = secrets.token_urlsafe(32)
        self.log_test("Secret generation", 
                     len(secret) >= 32, 
                     f"Generated secret length: {len(secret)}")
        
        # Test secret uniqueness
        secret1 = secrets.token_urlsafe(32)
        secret2 = secrets.token_urlsafe(32)
        self.log_test("Secret uniqueness", 
                     secret1 != secret2, 
                     "Generated secrets are unique")
        
        # Test secret strength (basic check)
        self.log_test("Secret strength", 
                     len(secret) >= 32 and secret.isalnum() == False,
                     "Secret meets minimum length and complexity")
    
    def test_file_permissions(self):
        """Test file permissions"""
        logger.info("Testing file permissions...")
        
        # Check .env file permissions
        env_file = self.base_dir / "backend" / ".env"
        if env_file.exists():
            stat = env_file.stat()
            secure_permissions = not (stat.st_mode & 0o044)
            self.log_test("ENV file permissions", 
                         secure_permissions,
                         "ENV file has secure permissions" if secure_permissions else "ENV file is readable by others")
        else:
            self.log_test("ENV file existence", False, "ENV file not found")
    
    def test_directory_structure(self):
        """Test required directory structure"""
        logger.info("Testing directory structure...")
        
        required_dirs = [
            self.base_dir / "backend" / "app",
            self.base_dir / "backend" / "agents",
            self.base_dir / "backend" / "scripts",
            self.base_dir / "logs",
            self.base_dir / "uploads",
            self.base_dir / "static"
        ]
        
        for dir_path in required_dirs:
            exists = dir_path.exists() and dir_path.is_dir()
            self.log_test(f"Directory {dir_path.name}", 
                         exists,
                         f"Path: {dir_path}")
    
    def test_required_files(self):
        """Test required files"""
        logger.info("Testing required files...")
        
        required_files = [
            self.base_dir / "backend" / "requirements.txt",
            self.base_dir / "backend" / "app" / "main.py",
            self.base_dir / "backend" / "app" / "core" / "config.py",
            self.base_dir / "backend" / "app" / "core" / "secrets.py",
            self.base_dir / "backend" / "app" / "core" / "security_middleware.py"
        ]
        
        for file_path in required_files:
            exists = file_path.exists() and file_path.is_file()
            self.log_test(f"File {file_path.name}", 
                         exists,
                         f"Path: {file_path}")
    
    def test_configuration_validation(self):
        """Test configuration validation"""
        logger.info("Testing configuration validation...")
        
        # Test environment variables
        env_file = self.base_dir / "backend" / ".env"
        if env_file.exists():
            with open(env_file, 'r') as f:
                content = f.read()
            
            # Check for required variables
            required_vars = [
                "ENVIRONMENT",
                "SECRET_KEY",
                "OPENAI_API_KEY",
                "SUPABASE_URL"
            ]
            
            for var in required_vars:
                has_var = var in content
                self.log_test(f"Config variable {var}", 
                             has_var,
                             f"Found in .env file" if has_var else "Missing from .env file")
            
            # Check for default/weak values
            weak_patterns = [
                "your-openai-api-key-here",
                "your-project.supabase.co",
                "your-super-secret-key-change-in-production"
            ]
            
            for pattern in weak_patterns:
                has_weak = pattern in content
                self.log_test(f"Weak config check: {pattern[:20]}...", 
                             not has_weak,
                             "No weak/default values found" if not has_weak else "Weak/default values detected")
        else:
            self.log_test("Configuration file", False, ".env file not found")
    
    def test_security_headers_config(self):
        """Test security headers configuration"""
        logger.info("Testing security headers configuration...")
        
        # Check if security middleware exists
        security_middleware_file = self.base_dir / "backend" / "app" / "core" / "security_middleware.py"
        if security_middleware_file.exists():
            with open(security_middleware_file, 'r') as f:
                content = f.read()
            
            # Check for security headers
            security_headers = [
                "X-XSS-Protection",
                "X-Content-Type-Options",
                "X-Frame-Options",
                "Content-Security-Policy",
                "Strict-Transport-Security"
            ]
            
            for header in security_headers:
                has_header = header in content
                self.log_test(f"Security header {header}", 
                             has_header,
                             f"Found in security middleware" if has_header else "Missing from security middleware")
        else:
            self.log_test("Security middleware", False, "Security middleware file not found")
    
    def run_all_tests(self):
        """Run all security tests"""
        logger.info("🔒 Starting security tests...")
        
        self.test_secret_generation()
        self.test_file_permissions()
        self.test_directory_structure()
        self.test_required_files()
        self.test_configuration_validation()
        self.test_security_headers_config()
        
        logger.info(f"📊 Test Results: {self.passed} passed, {self.failed} failed")
        
        if self.failed == 0:
            logger.info("🎉 All security tests passed!")
            return True
        else:
            logger.error(f"❌ {self.failed} security tests failed")
            return False

def main():
    """Main test function"""
    tests = SimpleSecurityTests()
    success = tests.run_all_tests()
    
    if success:
        logger.info("✅ Security validation completed successfully")
        sys.exit(0)
    else:
        logger.error("❌ Security validation failed")
        sys.exit(1)

if __name__ == "__main__":
    main()