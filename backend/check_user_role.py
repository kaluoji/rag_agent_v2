#!/usr/bin/env python
"""
Script para verificar qué valores tiene UserRole en tu proyecto
"""
import sys
from pathlib import Path

# Agregar backend al path
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))

# Configurar entorno
import os
os.environ["ENVIRONMENT"] = "development"
os.environ["OPENAI_API_KEY"] = "sk-test-key-12345678901234567890abcdef"
os.environ["SUPABASE_URL"] = "https://test.supabase.co"
os.environ["SUPABASE_KEY"] = "test-key"
os.environ["SUPABASE_SERVICE_KEY"] = "test-service-key"
os.environ["SECRET_KEY"] = "test-secret-key-at-least-32-characters-long"

try:
    from app.auth.models import UserRole
    
    print("✅ UserRole importado exitosamente")
    print("\nValores disponibles en UserRole:")
    print("-" * 40)
    
    # Mostrar todos los valores del enum
    for role in UserRole:
        print(f"  - UserRole.{role.name} = '{role.value}'")
    
    print("\n💡 Usa uno de estos valores en test_token_revocation.py línea 25")
    
except ImportError as e:
    print(f"❌ Error importando UserRole: {e}")
    print("\nVerificando si UserRole es un string simple...")
    
    try:
        from app.auth.models import User
        print("✅ User importado, UserRole podría ser un string simple")
        print("💡 Intenta usar role='user' o role='admin' en lugar de UserRole.USER")
    except ImportError as e2:
        print(f"❌ Error importando User: {e2}")

print("\n" + "=" * 50)
print("Solución rápida:")
print("1. Edita test_token_revocation.py")
print("2. Busca la línea 25: role=UserRole.USER")
print("3. Cámbiala por uno de los valores mostrados arriba")
print("   Por ejemplo: role=UserRole.user o role='user'")