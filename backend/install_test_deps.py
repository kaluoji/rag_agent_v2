#!/usr/bin/env python
"""
Script para instalar TODAS las dependencias necesarias para el proyecto y tests
"""
import subprocess
import sys
from pathlib import Path

def install_packages():
    """Instala todos los paquetes necesarios"""
    
    # Dependencias principales del proyecto
    core_packages = [
        # FastAPI y relacionados
        "fastapi>=0.109.0",
        "uvicorn[standard]>=0.27.0",
        "python-multipart>=0.0.6",
        "python-jose[cryptography]>=3.3.0",
        "passlib[bcrypt]>=1.7.4",
        "pydantic>=2.5.0",
        "pydantic-settings>=2.1.0",
        
        # JWT y autenticación
        "PyJWT>=2.8.0",
        "cryptography>=41.0.0",
        
        # Base de datos y cache
        "supabase>=2.3.0",
        "redis>=5.0.0",
        "sqlalchemy>=2.0.0",
        
        # OpenAI y ML
        "openai>=1.10.0",
        "tiktoken>=0.5.0",
        "langchain>=0.1.0",
        "langchain-openai>=0.0.5",
        
        # Utilidades
        "python-dotenv>=1.0.0",
        "httpx>=0.25.0",
        "aiofiles>=23.2.0",
        "tenacity>=8.2.0",
        
        # Procesamiento de archivos
        "pypdf>=3.17.0",
        "python-docx>=1.1.0",
        "openpyxl>=3.1.0",
        "pandas>=2.1.0",
        
        # Logging y monitoreo
        "loguru>=0.7.0",
        "prometheus-client>=0.19.0",
    ]
    
    # Dependencias específicas para testing
    test_packages = [
        # Testing básico
        "pytest>=8.0.0",
        "pytest-asyncio>=0.23.0",
        "pytest-mock>=3.12.0",
        "pytest-cov>=4.1.0",
        "pytest-env>=1.1.0",
        
        # Mocking y testing de APIs
        "pytest-mockito>=0.0.4",
        "responses>=0.24.0",
        "requests-mock>=1.11.0",
        "faker>=22.0.0",
        
        # Testing de FastAPI
        "httpx>=0.25.0",
        "asgi-lifespan>=2.1.0",
    ]
    
    all_packages = core_packages + test_packages
    
    print("📦 Instalando todas las dependencias del proyecto...")
    print("=" * 60)
    
    failed_packages = []
    
    for i, package in enumerate(all_packages, 1):
        print(f"\n[{i}/{len(all_packages)}] Instalando {package}...")
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", package],
            capture_output=True,
            text=True
        )
        
        if result.returncode != 0:
            print(f"  ❌ Error instalando {package}")
            failed_packages.append(package)
        else:
            print(f"  ✅ {package} instalado correctamente")
    
    print("\n" + "=" * 60)
    
    if failed_packages:
        print("❌ Los siguientes paquetes no se pudieron instalar:")
        for package in failed_packages:
            print(f"  - {package}")
        print("\nIntenta instalarlos manualmente con:")
        print(f"pip install {' '.join(failed_packages)}")
        return False
    else:
        print("✅ Todas las dependencias instaladas correctamente!")
        return True

def verify_installations():
    """Verifica que los paquetes críticos estén instalados"""
    print("\n🔍 Verificando instalaciones...")
    print("-" * 40)
    
    critical_imports = {
        "fastapi": "FastAPI",
        "jwt": "PyJWT",
        "pydantic": "Pydantic",
        "supabase": "Supabase",
        "openai": "OpenAI",
        "redis": "Redis",
        "pytest": "Pytest",
        "dotenv": "python-dotenv",
        "passlib": "Passlib",
        "jose": "python-jose",
    }
    
    all_ok = True
    for module, name in critical_imports.items():
        try:
            __import__(module)
            print(f"  ✅ {name} está instalado")
        except ImportError:
            print(f"  ❌ {name} NO está instalado")
            all_ok = False
    
    return all_ok

def create_requirements_file():
    """Crea un archivo requirements.txt actualizado"""
    requirements_content = """# Core dependencies
fastapi>=0.109.0
uvicorn[standard]>=0.27.0
python-multipart>=0.0.6
python-jose[cryptography]>=3.3.0
passlib[bcrypt]>=1.7.4
pydantic>=2.5.0
pydantic-settings>=2.1.0

# Authentication & Security
PyJWT>=2.8.0
cryptography>=41.0.0

# Database & Cache
supabase>=2.3.0
redis>=5.0.0
sqlalchemy>=2.0.0

# AI/ML
openai>=1.10.0
tiktoken>=0.5.0
langchain>=0.1.0
langchain-openai>=0.0.5

# File Processing
pypdf>=3.17.0
python-docx>=1.1.0
openpyxl>=3.1.0
pandas>=2.1.0

# Utilities
python-dotenv>=1.0.0
httpx>=0.25.0
aiofiles>=23.2.0
tenacity>=8.2.0

# Logging & Monitoring
loguru>=0.7.0
prometheus-client>=0.19.0

# Testing (optional but recommended)
pytest>=8.0.0
pytest-asyncio>=0.23.0
pytest-mock>=3.12.0
pytest-cov>=4.1.0
pytest-env>=1.1.0
faker>=22.0.0
responses>=0.24.0
requests-mock>=1.11.0
"""
    
    req_file = Path("requirements.txt")
    req_file.write_text(requirements_content)
    print(f"\n📄 Archivo requirements.txt creado/actualizado en: {req_file.absolute()}")

def main():
    """Función principal"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Instalar dependencias del proyecto")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Solo verificar instalaciones sin instalar"
    )
    parser.add_argument(
        "--create-requirements",
        action="store_true",
        help="Crear archivo requirements.txt"
    )
    
    args = parser.parse_args()
    
    if args.create_requirements:
        create_requirements_file()
        return 0
    
    if args.verify_only:
        if verify_installations():
            print("\n✅ Todas las dependencias críticas están instaladas")
            return 0
        else:
            print("\n❌ Faltan dependencias críticas")
            return 1
    
    # Instalar paquetes
    success = install_packages()
    
    if success:
        # Verificar instalaciones
        if verify_installations():
            print("\n🎉 ¡Todo listo! Puedes ejecutar los tests con: python run_tests.py")
            return 0
        else:
            print("\n⚠️  Algunas verificaciones fallaron, pero puedes intentar ejecutar los tests")
            return 1
    else:
        print("\n❌ Hubo errores durante la instalación")
        return 1

if __name__ == "__main__":
    sys.exit(main())