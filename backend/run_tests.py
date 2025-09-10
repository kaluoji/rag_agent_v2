#!/usr/bin/env python
"""
Script para ejecutar los tests con la configuración correcta
"""
import os
import sys
import subprocess
from pathlib import Path

def setup_test_environment():
    """Configura el entorno para los tests"""
    print("🔧 Configurando entorno de testing...")
    
    # Agregar backend al path
    backend_dir = Path(__file__).parent
    sys.path.insert(0, str(backend_dir))
    
    # Establecer variables de entorno
    os.environ["TESTING"] = "true"
    os.environ["ENVIRONMENT"] = "testing"
    os.environ["PYTHONPATH"] = str(backend_dir)
    
    # Cargar .env.test si existe
    env_test_file = backend_dir / ".env.test"
    if env_test_file.exists():
        print(f"✅ Cargando variables desde {env_test_file}")
        try:
            from dotenv import load_dotenv
            load_dotenv(env_test_file, override=True)
        except ImportError:
            print("⚠️  python-dotenv no está instalado")
            # Configurar manualmente las variables críticas
            set_default_env_vars()
    else:
        print("⚠️  .env.test no encontrado, usando valores por defecto")
        set_default_env_vars()

def set_default_env_vars():
    """Establece variables de entorno por defecto para testing"""
    defaults = {
        "OPENAI_API_KEY": "sk-test-key",
        "SUPABASE_URL": "https://test.supabase.co",
        "SUPABASE_KEY": "test-key",
        "SUPABASE_SERVICE_KEY": "test-service-key",
        "SECRET_KEY": "test-secret-key-12345678901234567890",
        "MASTER_KEY": "test-master-key-12345678901234567890",
        "REDIS_URL": "redis://localhost:6379",
        "CORS_ORIGINS": '["http://localhost:3000"]',
        "LOG_LEVEL": "DEBUG",
        "ALGORITHM": "HS256"
    }
    
    for key, value in defaults.items():
        os.environ.setdefault(key, value)

def check_dependencies():
    """Verifica las dependencias necesarias"""
    print("📦 Verificando dependencias...")
    
    required_packages = [
        "pytest",
        "pytest-asyncio",
        "pytest-mock"
    ]
    
    missing = []
    for package in required_packages:
        try:
            __import__(package.replace("-", "_"))
        except ImportError:
            missing.append(package)
    
    if missing:
        print(f"❌ Paquetes faltantes: {', '.join(missing)}")
        print(f"   Instala con: pip install {' '.join(missing)}")
        return False
    
    print("✅ Todas las dependencias están instaladas")
    return True

def run_specific_test(test_file=None):
    """Ejecuta un archivo de test específico o todos"""
    if not check_dependencies():
        return 1
    
    setup_test_environment()
    
    print("🧪 Ejecutando tests...")
    print("-" * 50)
    
    # Argumentos base para pytest
    pytest_args = [
        sys.executable, "-m", "pytest",
        "-v",  # Verbose
        "--tb=short",  # Traceback corto
        "--color=yes",  # Colores
        "-p", "no:warnings",  # No mostrar warnings
        "--asyncio-mode=auto",  # Modo asyncio automático
    ]
    
    # Agregar archivo específico o directorio
    if test_file:
        pytest_args.append(test_file)
    else:
        pytest_args.append("tests/")
    
    # Agregar coverage si está disponible
    try:
        import pytest_cov
        pytest_args.extend([
            "--cov=app",
            "--cov-report=term-missing",
            "--cov-report=html:htmlcov",
        ])
        print("📊 Coverage habilitado")
    except ImportError:
        print("ℹ️  pytest-cov no instalado, ejecutando sin coverage")
    
    # Ejecutar pytest
    result = subprocess.run(
        pytest_args,
        cwd=Path(__file__).parent,
        env=os.environ.copy()
    )
    
    print("-" * 50)
    if result.returncode == 0:
        print("✅ Tests completados exitosamente!")
    else:
        print(f"❌ Tests fallaron con código: {result.returncode}")
    
    return result.returncode

def run_security_tests():
    """Ejecuta solo los tests de seguridad"""
    print("🔒 Ejecutando tests de seguridad...")
    return run_specific_test("tests/test_security.py")

def run_simple_tests():
    """Ejecuta los tests simples que no requieren dependencias"""
    print("🔧 Ejecutando tests simples...")
    
    setup_test_environment()
    
    # Ejecutar directamente el script de tests simples
    test_file = Path(__file__).parent / "tests" / "test_security_simple.py"
    if test_file.exists():
        result = subprocess.run(
            [sys.executable, str(test_file)],
            cwd=Path(__file__).parent
        )
        return result.returncode
    else:
        print(f"❌ No se encontró {test_file}")
        return 1

def main():
    """Función principal"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Ejecutar tests del proyecto")
    parser.add_argument(
        "--security",
        action="store_true",
        help="Ejecutar solo tests de seguridad"
    )
    parser.add_argument(
        "--simple",
        action="store_true",
        help="Ejecutar solo tests simples sin dependencias"
    )
    parser.add_argument(
        "--file",
        type=str,
        help="Ejecutar un archivo de test específico"
    )
    
    args = parser.parse_args()
    
    if args.simple:
        return run_simple_tests()
    elif args.security:
        return run_security_tests()
    elif args.file:
        return run_specific_test(args.file)
    else:
        return run_specific_test()

if __name__ == "__main__":
    sys.exit(main())