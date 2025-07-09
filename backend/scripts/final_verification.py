#!/usr/bin/env python3
"""
Final verification script for RAG Agent production setup.
Comprehensive check of all components and configurations.
"""

import os
import sys
import logging
import subprocess
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class FinalVerification:
    """Final verification of production setup"""
    
    def __init__(self):
        self.base_dir = Path(__file__).parent.parent.parent
        self.backend_dir = self.base_dir / "backend"
        self.passed = 0
        self.failed = 0
        
    def log_check(self, test_name, passed, message=""):
        """Log verification results"""
        if passed:
            self.passed += 1
            logger.info(f"✅ {test_name}: PASSED {message}")
        else:
            self.failed += 1
            logger.error(f"❌ {test_name}: FAILED {message}")
    
    def verify_environment_files(self):
        """Verify environment files"""
        logger.info("Verifying environment files...")
        
        # Check for required environment files
        env_files = [
            self.backend_dir / ".env",
            self.backend_dir / ".env.production",
            self.backend_dir / ".env.example"
        ]
        
        for env_file in env_files:
            exists = env_file.exists()
            self.log_check(f"Environment file {env_file.name}", exists)
            
            if exists and env_file.name in [".env", ".env.production"]:
                # Check permissions
                stat = env_file.stat()
                secure = not (stat.st_mode & 0o044)
                self.log_check(f"Permissions {env_file.name}", secure)
    
    def verify_configuration(self):
        """Verify configuration using our standalone validator"""
        logger.info("Verifying configuration...")
        
        try:
            result = subprocess.run([
                sys.executable, 
                str(self.backend_dir / "scripts" / "validate_config_standalone.py"),
                "--production"
            ], capture_output=True, text=True, cwd=self.backend_dir)
            
            success = result.returncode == 0
            self.log_check("Configuration validation", success, 
                          "Production config valid" if success else f"Exit code: {result.returncode}")
            
        except Exception as e:
            self.log_check("Configuration validation", False, f"Error: {e}")
    
    def verify_security_tests(self):
        """Verify security tests"""
        logger.info("Verifying security tests...")
        
        try:
            result = subprocess.run([
                sys.executable,
                str(self.backend_dir / "tests" / "test_security_simple.py")
            ], capture_output=True, text=True, cwd=self.backend_dir)
            
            success = result.returncode == 0
            self.log_check("Security tests", success,
                          "All security tests passed" if success else f"Exit code: {result.returncode}")
            
        except Exception as e:
            self.log_check("Security tests", False, f"Error: {e}")
    
    def verify_directory_structure(self):
        """Verify complete directory structure"""
        logger.info("Verifying directory structure...")
        
        required_dirs = [
            # Core application directories
            self.backend_dir / "app" / "api",
            self.backend_dir / "app" / "core",
            self.backend_dir / "app" / "auth",
            self.backend_dir / "agents",
            self.backend_dir / "scripts",
            self.backend_dir / "tests",
            
            # Production directories
            self.base_dir / "logs",
            self.base_dir / "uploads",
            self.base_dir / "static",
            self.base_dir / "output" / "reports"
        ]
        
        for directory in required_dirs:
            exists = directory.exists() and directory.is_dir()
            self.log_check(f"Directory {directory.relative_to(self.base_dir)}", exists)
    
    def verify_core_files(self):
        """Verify core application files"""
        logger.info("Verifying core application files...")
        
        core_files = [
            # Main application
            self.backend_dir / "app" / "main.py",
            
            # Core configuration
            self.backend_dir / "app" / "core" / "config.py",
            self.backend_dir / "app" / "core" / "secrets.py",
            self.backend_dir / "app" / "core" / "security_middleware.py",
            self.backend_dir / "app" / "core" / "health.py",
            
            # API endpoints
            self.backend_dir / "app" / "api" / "routes.py",
            self.backend_dir / "app" / "api" / "health.py",
            
            # Authentication
            self.backend_dir / "app" / "auth" / "routes.py",
            self.backend_dir / "app" / "auth" / "security.py",
            
            # Requirements
            self.backend_dir / "requirements.txt"
        ]
        
        for file_path in core_files:
            exists = file_path.exists() and file_path.is_file()
            self.log_check(f"File {file_path.relative_to(self.backend_dir)}", exists)
    
    def verify_security_implementation(self):
        """Verify security implementation details"""
        logger.info("Verifying security implementation...")
        
        # Check if config.py has proper validation
        config_file = self.backend_dir / "app" / "core" / "config.py"
        if config_file.exists():
            with open(config_file, 'r') as f:
                content = f.read()
                
            security_features = [
                ("Pydantic validators", "@validator" in content),
                ("Secret key validation", "validate_secret_key" in content),
                ("Environment validation", "validate_environment" in content),
                ("CORS validation", "validate_cors_origins" in content),
                ("Production validation", "_validate_production_config" in content)
            ]
            
            for feature_name, exists in security_features:
                self.log_check(f"Security feature: {feature_name}", exists)
        
        # Check security middleware
        middleware_file = self.backend_dir / "app" / "core" / "security_middleware.py"
        if middleware_file.exists():
            with open(middleware_file, 'r') as f:
                content = f.read()
                
            middleware_features = [
                ("Security headers", "SecurityHeadersMiddleware" in content),
                ("Rate limiting", "RateLimitMiddleware" in content),
                ("Request validation", "RequestValidationMiddleware" in content),
                ("Audit logging", "AuditMiddleware" in content),
                ("CSP headers", "Content-Security-Policy" in content)
            ]
            
            for feature_name, exists in middleware_features:
                self.log_check(f"Middleware feature: {feature_name}", exists)
    
    def verify_production_readiness(self):
        """Verify production readiness indicators"""
        logger.info("Verifying production readiness...")
        
        # Check environment configuration
        env_file = self.backend_dir / ".env.production"
        if env_file.exists():
            with open(env_file, 'r') as f:
                content = f.read()
            
            production_checks = [
                ("Production environment", "ENVIRONMENT=production" in content),
                ("Debug disabled", "DEBUG=false" in content),
                ("HTTPS CORS origins", "https://" in content and "localhost" not in content.split("CORS_ORIGINS=")[1].split("\n")[0]),
                ("Production Redis", "production-redis" in content),
                ("Strong secret key", len(content.split("SECRET_KEY=")[1].split("\n")[0]) >= 64)
            ]
            
            for check_name, passed in production_checks:
                self.log_check(f"Production check: {check_name}", passed)
    
    def run_verification(self):
        """Run complete verification"""
        logger.info("🔍 Starting final verification of RAG Agent production setup...")
        
        self.verify_environment_files()
        self.verify_configuration()
        self.verify_security_tests()
        self.verify_directory_structure()
        self.verify_core_files()
        self.verify_security_implementation()
        self.verify_production_readiness()
        
        # Summary
        total_checks = self.passed + self.failed
        logger.info(f"📊 Verification Results: {self.passed}/{total_checks} checks passed")
        
        if self.failed == 0:
            logger.info("🎉 All verification checks passed! System is ready for production.")
            logger.info("📋 Next steps for deployment:")
            logger.info("   1. Update .env.production with real API keys and database credentials")
            logger.info("   2. Install production dependencies: pip install -r requirements.txt")
            logger.info("   3. Set up external services (Redis, monitoring)")
            logger.info("   4. Configure reverse proxy/load balancer")
            logger.info("   5. Set up backup and monitoring procedures")
            logger.info("   6. Run final integration tests")
            return True
        else:
            logger.error(f"❌ {self.failed} verification checks failed. Review and fix issues before production deployment.")
            return False

def main():
    """Main verification function"""
    verifier = FinalVerification()
    success = verifier.run_verification()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())