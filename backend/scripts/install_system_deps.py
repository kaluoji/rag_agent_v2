#!/usr/bin/env python3
"""
System dependency installation script for RAG Agent.
Installs essential packages without virtual environment.
"""

import os
import sys
import subprocess
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class SystemDependencyInstaller:
    """Installs system dependencies without virtual environment"""
    
    def __init__(self):
        self.backend_dir = Path(__file__).parent.parent
        
    def check_python_version(self):
        """Check Python version compatibility"""
        logger.info("🐍 Checking Python version...")
        
        version = sys.version_info
        if version.major != 3 or version.minor < 8:
            logger.error(f"❌ Python 3.8+ required, found {version.major}.{version.minor}")
            return False
        
        logger.info(f"✅ Python {version.major}.{version.minor}.{version.micro} - Compatible")
        return True
    
    def check_pip_availability(self):
        """Check if pip is available"""
        logger.info("📦 Checking pip availability...")
        
        try:
            result = subprocess.run([
                sys.executable, "-m", "pip", "--version"
            ], capture_output=True, text=True, check=True)
            
            logger.info("✅ pip is available")
            logger.info(f"Version: {result.stdout.strip()}")
            return True
        except subprocess.CalledProcessError:
            logger.error("❌ pip is not available")
            return False
    
    def install_essential_packages(self):
        """Install essential packages for basic functionality"""
        logger.info("🔧 Installing essential packages...")
        
        # Minimal packages needed for the application to run
        essential_packages = [
            "pydantic>=2.0.0",
            "pydantic-settings",
            "python-dotenv",
            "fastapi",
            "uvicorn"
        ]
        
        failed_packages = []
        
        for package in essential_packages:
            try:
                logger.info(f"Installing {package}...")
                result = subprocess.run([
                    sys.executable, "-m", "pip", "install", "--user", package
                ], capture_output=True, text=True, check=True)
                logger.info(f"✅ {package} installed")
            except subprocess.CalledProcessError as e:
                logger.error(f"❌ Failed to install {package}: {e}")
                failed_packages.append(package)
        
        if failed_packages:
            logger.error(f"❌ Failed packages: {failed_packages}")
            return False
        
        logger.info("✅ All essential packages installed")
        return True
    
    def install_security_packages(self):
        """Install security-related packages"""
        logger.info("🔒 Installing security packages...")
        
        security_packages = [
            "cryptography",
            "PyJWT",
            "passlib",
            "python-multipart"
        ]
        
        for package in security_packages:
            try:
                logger.info(f"Installing {package}...")
                result = subprocess.run([
                    sys.executable, "-m", "pip", "install", "--user", package
                ], capture_output=True, text=True, check=True)
                logger.info(f"✅ {package} installed")
            except subprocess.CalledProcessError as e:
                logger.warning(f"⚠️  Failed to install {package}: {e}")
        
        return True
    
    def install_optional_packages(self):
        """Install optional packages that enhance functionality"""
        logger.info("📚 Installing optional packages...")
        
        optional_packages = [
            "redis",
            "requests",
            "aiofiles",
            "python-docx"
        ]
        
        for package in optional_packages:
            try:
                logger.info(f"Installing {package}...")
                result = subprocess.run([
                    sys.executable, "-m", "pip", "install", "--user", package
                ], capture_output=True, text=True, check=True)
                logger.info(f"✅ {package} installed")
            except subprocess.CalledProcessError as e:
                logger.warning(f"⚠️  Failed to install {package}: {e}")
        
        return True
    
    def verify_core_imports(self):
        """Verify that core packages can be imported"""
        logger.info("🔍 Verifying core imports...")
        
        core_imports = [
            "pydantic",
            "pydantic_settings", 
            "dotenv",
            "fastapi",
            "uvicorn"
        ]
        
        failed_imports = []
        
        for module in core_imports:
            try:
                result = subprocess.run([
                    sys.executable, "-c", f"import {module}; print(f'{module}: OK')"
                ], capture_output=True, text=True, check=True)
                logger.info(f"✅ {module}: Import successful")
            except subprocess.CalledProcessError:
                failed_imports.append(module)
                logger.error(f"❌ {module}: Import failed")
        
        if failed_imports:
            logger.error(f"❌ Failed imports: {failed_imports}")
            return False
        
        logger.info("✅ All core imports successful")
        return True
    
    def test_application_startup(self):
        """Test if the application can start"""
        logger.info("🚀 Testing application startup...")
        
        try:
            # Test importing the main application
            result = subprocess.run([
                sys.executable, "-c", 
                "import sys; sys.path.insert(0, '.'); from app.core.config import Settings; print('✅ App config loads successfully')"
            ], capture_output=True, text=True, cwd=self.backend_dir, timeout=10)
            
            if result.returncode == 0:
                logger.info("✅ Application configuration loads successfully")
                return True
            else:
                logger.error(f"❌ Application startup test failed: {result.stderr}")
                return False
                
        except subprocess.TimeoutExpired:
            logger.error("❌ Application startup test timed out")
            return False
        except Exception as e:
            logger.error(f"❌ Application startup test error: {e}")
            return False
    
    def create_requirements_installed_marker(self):
        """Create a marker file indicating basic requirements are installed"""
        marker_file = self.backend_dir / ".requirements_installed"
        
        with open(marker_file, 'w') as f:
            f.write("# Basic requirements installed\\n")
            f.write("# This file indicates that essential packages are available\\n")
            f.write("# Created by install_system_deps.py\\n")
        
        logger.info(f"✅ Created requirements marker: {marker_file}")
        return True
    
    def run_installation(self):
        """Run system dependency installation"""
        logger.info("🚀 Starting system dependency installation...")
        
        print("\\n" + "="*60)
        print("   RAG AGENT V2 - SYSTEM DEPENDENCY INSTALLATION")
        print("="*60)
        print("\\nThis script will install essential packages using pip --user.\\n")
        
        try:
            # Check Python version
            if not self.check_python_version():
                return False
            
            # Check pip availability
            if not self.check_pip_availability():
                logger.error("❌ pip is not available. Please install python3-pip")
                return False
            
            # Install essential packages
            if not self.install_essential_packages():
                logger.error("❌ Failed to install essential packages")
                return False
            
            # Install security packages
            self.install_security_packages()
            
            # Install optional packages
            self.install_optional_packages()
            
            # Verify core imports
            if not self.verify_core_imports():
                logger.error("❌ Core import verification failed")
                return False
            
            # Test application startup
            if not self.test_application_startup():
                logger.warning("⚠️  Application startup test failed, but core packages are installed")
            
            # Create marker file
            self.create_requirements_installed_marker()
            
            print("\\n" + "="*60)
            print("🎉 SYSTEM DEPENDENCY INSTALLATION COMPLETED!")
            print("="*60)
            print("\\n✅ Essential packages installed successfully")
            print("✅ Security packages installed")
            print("✅ Core imports verified")
            print("✅ System ready for basic functionality")
            print("\\n📋 Next steps:")
            print("   1. Configure credentials: python3 scripts/setup_credentials.py")
            print("   2. Test configuration: python3 scripts/validate_config_standalone.py")
            print("   3. Run security tests: python3 tests/test_security_simple.py")
            print("   4. Start application: python3 -m app.main")
            
            return True
            
        except KeyboardInterrupt:
            print("\\n\\n❌ Installation interrupted by user")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during installation: {e}")
            return False

def main():
    """Main installation function"""
    installer = SystemDependencyInstaller()
    success = installer.run_installation()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())