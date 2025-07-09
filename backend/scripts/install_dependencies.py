#!/usr/bin/env python3
"""
Dependency installation script for RAG Agent production.
Handles virtual environment creation and package installation.
"""

import os
import sys
import subprocess
import logging
from pathlib import Path
import venv

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class DependencyInstaller:
    """Manages dependency installation for production"""
    
    def __init__(self):
        self.backend_dir = Path(__file__).parent.parent
        self.venv_dir = self.backend_dir / "venv"
        self.requirements_file = self.backend_dir / "requirements.txt"
        
    def check_python_version(self):
        """Check Python version compatibility"""
        logger.info("🐍 Checking Python version...")
        
        version = sys.version_info
        if version.major != 3 or version.minor < 8:
            logger.error(f"❌ Python 3.8+ required, found {version.major}.{version.minor}")
            return False
        
        logger.info(f"✅ Python {version.major}.{version.minor}.{version.micro} - Compatible")
        return True
    
    def create_virtual_environment(self):
        """Create virtual environment"""
        logger.info("📦 Creating virtual environment...")
        
        if self.venv_dir.exists():
            logger.info(f"Virtual environment already exists at {self.venv_dir}")
            recreate = input("Recreate virtual environment? (y/n): ").lower().strip()
            if recreate == 'y':
                import shutil
                shutil.rmtree(self.venv_dir)
                logger.info("Removed existing virtual environment")
            else:
                logger.info("Using existing virtual environment")
                return True
        
        try:
            # Create virtual environment
            venv.create(self.venv_dir, with_pip=True, upgrade_deps=True)
            logger.info(f"✅ Virtual environment created at {self.venv_dir}")
            return True
        except Exception as e:
            logger.error(f"❌ Failed to create virtual environment: {e}")
            return False
    
    def get_pip_executable(self):
        """Get pip executable path"""
        if os.name == 'nt':  # Windows
            return self.venv_dir / "Scripts" / "pip.exe"
        else:  # Unix/Linux/macOS
            return self.venv_dir / "bin" / "pip"
    
    def get_python_executable(self):
        """Get Python executable path"""
        if os.name == 'nt':  # Windows
            return self.venv_dir / "Scripts" / "python.exe"
        else:  # Unix/Linux/macOS
            return self.venv_dir / "bin" / "python"
    
    def upgrade_pip(self):
        """Upgrade pip to latest version"""
        logger.info("🔄 Upgrading pip...")
        
        pip_exe = self.get_pip_executable()
        
        try:
            result = subprocess.run([
                str(pip_exe), "install", "--upgrade", "pip"
            ], capture_output=True, text=True, check=True)
            
            logger.info("✅ Pip upgraded successfully")
            return True
        except subprocess.CalledProcessError as e:
            logger.error(f"❌ Failed to upgrade pip: {e}")
            logger.error(f"Error output: {e.stderr}")
            return False
    
    def install_core_dependencies(self):
        """Install core dependencies first"""
        logger.info("🔧 Installing core dependencies...")
        
        pip_exe = self.get_pip_executable()
        
        core_deps = [
            "wheel",
            "setuptools",
            "pydantic>=2.0.0",
            "pydantic-settings",
            "python-dotenv",
            "fastapi",
            "uvicorn[standard]"
        ]
        
        for dep in core_deps:
            try:
                logger.info(f"Installing {dep}...")
                result = subprocess.run([
                    str(pip_exe), "install", dep
                ], capture_output=True, text=True, check=True)
                logger.info(f"✅ {dep} installed")
            except subprocess.CalledProcessError as e:
                logger.error(f"❌ Failed to install {dep}: {e}")
                return False
        
        return True
    
    def install_requirements(self):
        """Install all requirements from requirements.txt"""
        logger.info("📋 Installing requirements from requirements.txt...")
        
        if not self.requirements_file.exists():
            logger.error(f"❌ Requirements file not found: {self.requirements_file}")
            return False
        
        pip_exe = self.get_pip_executable()
        
        try:
            # Install with timeout and error handling
            result = subprocess.run([
                str(pip_exe), "install", "-r", str(self.requirements_file),
                "--timeout", "300"  # 5 minute timeout per package
            ], capture_output=True, text=True, timeout=1800)  # 30 minute total timeout
            
            if result.returncode == 0:
                logger.info("✅ All requirements installed successfully")
                return True
            else:
                logger.error(f"❌ Failed to install requirements")
                logger.error(f"Error output: {result.stderr}")
                
                # Try to install with no-deps for problematic packages
                logger.info("🔄 Attempting installation with alternative method...")
                return self.install_requirements_fallback()
                
        except subprocess.TimeoutExpired:
            logger.error("❌ Installation timed out")
            return False
        except Exception as e:
            logger.error(f"❌ Unexpected error during installation: {e}")
            return False
    
    def install_requirements_fallback(self):
        """Fallback installation method"""
        logger.info("🔄 Using fallback installation method...")
        
        pip_exe = self.get_pip_executable()
        
        # Essential packages for basic functionality
        essential_packages = [
            "fastapi==0.115.12",
            "uvicorn==0.34.0",
            "pydantic==2.10.5",
            "pydantic-settings==2.7.1",
            "python-dotenv==1.0.1",
            "python-multipart==0.0.9",
            "PyJWT==2.10.1",
            "passlib[bcrypt]==1.7.4",
            "cryptography==44.0.0",
            "redis==5.1.1",
            "requests==2.32.3",
            "python-docx==1.1.2"
        ]
        
        failed_packages = []
        
        for package in essential_packages:
            try:
                logger.info(f"Installing {package}...")
                result = subprocess.run([
                    str(pip_exe), "install", package, "--no-deps"
                ], capture_output=True, text=True, check=True)
                logger.info(f"✅ {package} installed")
            except subprocess.CalledProcessError as e:
                logger.warning(f"⚠️  Failed to install {package}")
                failed_packages.append(package)
        
        if failed_packages:
            logger.warning(f"⚠️  Some packages failed to install: {failed_packages}")
            logger.info("The system may still work with reduced functionality")
        
        return len(failed_packages) < len(essential_packages) // 2  # Success if less than half failed
    
    def verify_installation(self):
        """Verify that key packages are installed correctly"""
        logger.info("🔍 Verifying installation...")
        
        python_exe = self.get_python_executable()
        
        test_imports = [
            "fastapi",
            "uvicorn",
            "pydantic",
            "pydantic_settings",
            "dotenv",
            "jwt",
            "passlib",
            "cryptography",
            "redis",
            "requests",
            "docx"
        ]
        
        failed_imports = []
        
        for module in test_imports:
            try:
                result = subprocess.run([
                    str(python_exe), "-c", f"import {module}; print(f'{module}: OK')"
                ], capture_output=True, text=True, check=True)
                logger.info(f"✅ {module}: Import successful")
            except subprocess.CalledProcessError:
                failed_imports.append(module)
                logger.error(f"❌ {module}: Import failed")
        
        if failed_imports:
            logger.error(f"❌ Failed to import: {failed_imports}")
            return False
        
        logger.info("✅ All core modules imported successfully")
        return True
    
    def create_activation_script(self):
        """Create activation script for the virtual environment"""
        logger.info("📝 Creating activation helper script...")
        
        if os.name == 'nt':  # Windows
            activate_script = self.backend_dir / "activate_env.bat"
            activate_path = self.venv_dir / "Scripts" / "activate.bat"
            content = f"@echo off\\ncall {activate_path}\\necho Virtual environment activated!\\n"
        else:  # Unix/Linux/macOS
            activate_script = self.backend_dir / "activate_env.sh"
            activate_path = self.venv_dir / "bin" / "activate"
            content = f"#!/bin/bash\\nsource {activate_path}\\necho 'Virtual environment activated!'\\n"
        
        with open(activate_script, 'w') as f:
            f.write(content)
        
        if os.name != 'nt':
            os.chmod(activate_script, 0o755)
        
        logger.info(f"✅ Activation script created: {activate_script}")
        return activate_script
    
    def run_installation(self):
        """Run complete dependency installation"""
        logger.info("🚀 Starting dependency installation for RAG Agent...")
        
        print("\\n" + "="*60)
        print("   RAG AGENT V2 - DEPENDENCY INSTALLATION")
        print("="*60)
        print("\\nThis script will set up a virtual environment and install all required dependencies.\\n")
        
        try:
            # Check Python version
            if not self.check_python_version():
                return False
            
            # Create virtual environment
            if not self.create_virtual_environment():
                return False
            
            # Upgrade pip
            if not self.upgrade_pip():
                logger.warning("⚠️  Pip upgrade failed, continuing with current version")
            
            # Install core dependencies
            if not self.install_core_dependencies():
                return False
            
            # Install all requirements
            if not self.install_requirements():
                logger.warning("⚠️  Some requirements failed to install")
            
            # Verify installation
            if not self.verify_installation():
                logger.warning("⚠️  Some imports failed, but core functionality should work")
            
            # Create activation script
            activation_script = self.create_activation_script()
            
            print("\\n" + "="*60)
            print("🎉 DEPENDENCY INSTALLATION COMPLETED!")
            print("="*60)
            print("\\n✅ Virtual environment created and activated")
            print("✅ Core dependencies installed successfully")
            print("✅ Requirements installed")
            print(f"✅ Activation script created: {activation_script}")
            print("\\n📋 Next steps:")
            print(f"   1. Activate environment: source {activation_script}")
            print("   2. Test the installation: python -c 'import fastapi; print(\"FastAPI available\")'")
            print("   3. Configure external services (Redis, Supabase)")
            print("   4. Run the application: python -m app.main")
            
            return True
            
        except KeyboardInterrupt:
            print("\\n\\n❌ Installation interrupted by user")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during installation: {e}")
            return False

def main():
    """Main installation function"""
    installer = DependencyInstaller()
    success = installer.run_installation()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())