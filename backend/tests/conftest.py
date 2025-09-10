"""
Configuración de pytest para los tests del proyecto RAG Agent
"""
import sys
import os
from pathlib import Path
import pytest
from typing import AsyncGenerator, Generator
from unittest.mock import Mock, patch, MagicMock, AsyncMock
import asyncio

# Agregar el directorio backend al path de Python
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

# Import test configuration FIRST to set up environment
from tests.test_config import create_mock_redis

# Configurar variables de entorno ANTES de importar cualquier módulo de la app
os.environ["TESTING"] = "true"
os.environ["ENVIRONMENT"] = "testing"

# Cargar .env.test si existe
test_env_file = backend_dir / ".env.test"
if test_env_file.exists():
    from dotenv import load_dotenv
    load_dotenv(test_env_file, override=True)
else:
    # Configurar valores mínimos si no existe .env.test
    os.environ.setdefault("OPENAI_API_KEY", "sk-test-key")
    os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
    os.environ.setdefault("SUPABASE_KEY", "test-key")
    os.environ.setdefault("SUPABASE_SERVICE_KEY", "test-service-key")
    os.environ.setdefault("SECRET_KEY", "test-secret-key-12345678901234567890")
    os.environ.setdefault("MASTER_KEY", "test-master-key-12345678901234567890")
    os.environ.setdefault("ALGORITHM", "HS256")
    os.environ.setdefault("REDIS_URL", "redis://localhost:6379")
    os.environ.setdefault("CORS_ORIGINS", '["http://localhost:3000"]')
    os.environ.setdefault("LOG_LEVEL", "DEBUG")
    os.environ.setdefault("AZURE_CLIENT_ID", "test-client-id-12345")
    os.environ.setdefault("AZURE_CLIENT_SECRET", "test-client-secret-67890")
    os.environ.setdefault("AZURE_TENANT_ID", "test-tenant-id-abcde")
    os.environ.setdefault("AZURE_AUTHORITY", "https://login.microsoftonline.com")

# Configuración de pytest-asyncio
pytest_plugins = ("pytest_asyncio",)

def pytest_configure(config):
    """Configuración global de pytest"""
    config.option.asyncio_default_fixture_loop_scope = "function"
    
    # Agregar marcadores personalizados
    config.addinivalue_line(
        "markers", "unit: mark test as a unit test"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as an integration test"
    )
    config.addinivalue_line(
        "markers", "security: mark test as a security test"
    )

# Event loop fixture para tests asíncronos
@pytest.fixture(scope="function")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

# Fixtures globales
@pytest.fixture
def mock_settings():
    """Mock de configuración para tests"""
    from unittest.mock import MagicMock
    
    settings = MagicMock()
    settings.ENVIRONMENT = "testing"
    settings.DEBUG = True
    settings.TESTING = True
    settings.OPENAI_API_KEY = "sk-test-key"
    settings.openai_api_key = "sk-test-key"
    settings.SUPABASE_URL = "https://test.supabase.co"
    settings.supabase_url = "https://test.supabase.co"
    settings.SUPABASE_KEY = "test-key"
    settings.supabase_key = "test-key"
    settings.SUPABASE_SERVICE_KEY = "test-service-key"
    settings.supabase_service_key = "test-service-key"
    settings.SECRET_KEY = "test-secret-key-12345678901234567890"
    settings.secret_key = "test-secret-key-12345678901234567890"
    settings.MASTER_KEY = "test-master-key-12345678901234567890"
    settings.ALGORITHM = "HS256"
    settings.ACCESS_TOKEN_EXPIRE_MINUTES = 30
    settings.REFRESH_TOKEN_EXPIRE_DAYS = 7
    settings.CORS_ORIGINS = ["http://localhost:3000"]
    settings.LOG_LEVEL = "DEBUG"
    settings.REDIS_URL = "redis://localhost:6379"
    settings.REDIS_PASSWORD = ""
    settings.RATE_LIMIT_REQUESTS = 100
    settings.RATE_LIMIT_WINDOW = 60
    settings.MAX_FILE_SIZE = 10485760
    settings.ALLOWED_EXTENSIONS = [".pdf", ".txt", ".docx", ".md"]
    settings.BCRYPT_ROUNDS = 4
    settings.is_production = False
    settings.is_development = False
    settings.is_testing = True
    
    return settings

@pytest.fixture
def mock_supabase_client():
    """Mock del cliente de Supabase"""
    client = MagicMock()
    
    # Mock auth
    client.auth.sign_in_with_password.return_value = MagicMock(
        user=MagicMock(
            id="test-user-id",
            email="test@example.com",
            user_metadata={"username": "testuser"}
        )
    )
    client.auth.sign_out.return_value = None
    client.auth.get_user.return_value = MagicMock(
        user=MagicMock(id="test-user-id", email="test@example.com")
    )
    
    # Mock database operations
    client.table.return_value.select.return_value.execute.return_value.data = []
    client.table.return_value.insert.return_value.execute.return_value.data = [{"id": 1}]
    client.table.return_value.update.return_value.eq.return_value.execute.return_value.data = [{"id": 1}]
    client.table.return_value.delete.return_value.eq.return_value.execute.return_value = None
    
    return client

@pytest.fixture
def mock_redis_client():
    """Mock del cliente Redis"""
    client = MagicMock()
    
    # Mock basic operations
    client.ping.return_value = True
    client.get.return_value = None
    client.set.return_value = True
    client.delete.return_value = 1
    client.exists.return_value = 0
    client.expire.return_value = True
    client.ttl.return_value = -1
    
    # Mock hash operations
    client.hset.return_value = 1
    client.hget.return_value = None
    client.hgetall.return_value = {}
    client.hdel.return_value = 1
    
    # Mock pipeline
    pipeline = MagicMock()
    pipeline.execute.return_value = []
    client.pipeline.return_value = pipeline
    
    # Mock info
    client.info.return_value = {"redis_version": "6.0.0"}
    
    return client

@pytest.fixture
async def mock_jwt_handler():
    """Mock del manejador JWT"""
    handler = MagicMock()
    
    # Mock token creation
    handler.create_access_token = MagicMock(return_value="test-access-token")
    handler.create_refresh_token = MagicMock(return_value="test-refresh-token")
    
    # Mock token verification
    handler.decode_token = AsyncMock(return_value={
        "sub": "test-user-id",
        "username": "testuser",
        "email": "test@example.com",
        "type": "access",
        "jti": "test-jti-123"
    })
    handler.verify_token = AsyncMock(return_value=True)
    
    # Mock token revocation
    handler.revoke_token = MagicMock(return_value=True)
    handler.revoke_multiple_tokens = MagicMock(return_value={"success": 1, "failed": 0, "errors": []})
    handler.is_token_revoked = MagicMock(return_value=False)
    
    # Mock properties
    handler.secret_key = "test-secret-key"
    handler.algorithm = "HS256"
    
    return handler

@pytest.fixture
def mock_user():
    """Mock de usuario para tests"""
    from app.auth.models import User, UserRole
    
    return User(
        id=1,
        username="testuser",
        email="test@example.com",
        hashed_password="$2b$12$hashed_password_here",
        role=UserRole.USER,
        is_active=True,
        created_at="2024-01-01T00:00:00Z",
        updated_at="2024-01-01T00:00:00Z"
    )

@pytest.fixture
def mock_openai_client():
    """Mock del cliente OpenAI"""
    client = MagicMock()
    
    # Mock chat completions
    completion = MagicMock()
    completion.choices = [
        MagicMock(
            message=MagicMock(content="Test response"),
            finish_reason="stop"
        )
    ]
    completion.model = "gpt-3.5-turbo"
    completion.usage = MagicMock(
        prompt_tokens=10,
        completion_tokens=20,
        total_tokens=30
    )
    
    client.chat.completions.create.return_value = completion
    
    # Mock embeddings
    embedding = MagicMock()
    embedding.data = [MagicMock(embedding=[0.1] * 1536)]
    embedding.model = "text-embedding-3-small"
    
    client.embeddings.create.return_value = embedding
    
    return client

@pytest.fixture
def mock_fastapi_app():
    """Mock de aplicación FastAPI"""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    
    app = FastAPI()
    
    # Add basic routes for testing
    @app.get("/health")
    async def health():
        return {"status": "healthy"}
    
    @app.get("/test")
    async def test():
        return {"message": "test"}
    
    return app

@pytest.fixture
def test_client(mock_fastapi_app):
    """Cliente de test para FastAPI"""
    from fastapi.testclient import TestClient
    return TestClient(mock_fastapi_app)

@pytest.fixture
def auth_headers():
    """Headers de autenticación para tests"""
    return {"Authorization": "Bearer test-access-token"}

@pytest.fixture
def authenticated_client():
    """Cliente autenticado para tests de endpoints protegidos"""
    from app.main import app
    from fastapi.testclient import TestClient
    
    client = TestClient(app)
    
    # Create a method to set auth headers automatically
    def make_authenticated_request(method, url, **kwargs):
        if 'headers' not in kwargs:
            kwargs['headers'] = {}
        kwargs['headers']['Authorization'] = 'Bearer test-access-token'
        return getattr(client, method.lower())(url, **kwargs)
    
    # Add authenticated request methods
    client.auth_get = lambda url, **kwargs: make_authenticated_request('GET', url, **kwargs)
    client.auth_post = lambda url, **kwargs: make_authenticated_request('POST', url, **kwargs)
    client.auth_put = lambda url, **kwargs: make_authenticated_request('PUT', url, **kwargs)
    client.auth_delete = lambda url, **kwargs: make_authenticated_request('DELETE', url, **kwargs)
    
    return client

# Fixtures para archivos temporales
@pytest.fixture
def temp_dir(tmp_path):
    """Directorio temporal para tests"""
    return tmp_path

@pytest.fixture
def temp_file(temp_dir):
    """Archivo temporal para tests"""
    file_path = temp_dir / "test_file.txt"
    file_path.write_text("Test content")
    return file_path

# Cleanup fixture
@pytest.fixture(autouse=True)
def cleanup():
    """Limpieza automática después de cada test"""
    yield
    # Aquí puedes agregar código de limpieza si es necesario
    pass

# Mock para evitar llamadas reales a APIs externas
@pytest.fixture(autouse=True)
def mock_external_apis():
    """Mock automático de APIs externas"""
    
    # Mock missing modules that may not be installed
    import sys
    modules_to_mock = [
        'pydantic_ai', 'pydantic_ai.Agent', 'pydantic_ai.RunContext', 
        'pydantic_ai.models', 'pydantic_ai.models.openai', 'pydantic_ai.models.anthropic',
        'nltk', 'nltk.tokenize', 'nltk.corpus', 'nltk.corpus.stopwords',
        'sklearn', 'sklearn.feature_extraction', 'sklearn.feature_extraction.text',
        'sklearn.metrics', 'sklearn.metrics.pairwise',
        'transformers', 'torch', 'torchvision', 'torchaudio',
        'rank_bm25', 'numpy', 'pandas', 'matplotlib', 'seaborn', 'plotly',
        'sentence_transformers', 'chromadb', 'faiss', 'qdrant_client',
        'beautifulsoup4', 'bs4', 'lxml', 'html5lib', 'docx', 'python_docx',
        'PyPDF2', 'reportlab', 'jinja2', 'markdown', 'requests_html',
        'selenium', 'webdriver_manager'
    ]
    
    for module in modules_to_mock:
        if module not in sys.modules:
            sys.modules[module] = MagicMock()
    
    with patch('redis.Redis') as mock_redis_class, \
         patch('redis.from_url') as mock_redis_from_url, \
         patch('app.auth.jwt_handler.jwt_handler.verify_token') as mock_verify_token, \
         patch('app.auth.jwt_handler.jwt_handler.is_token_revoked') as mock_is_revoked, \
         patch('app.services.user_service.get_user_service') as mock_user_service:
        
        # Mock Redis - make it work with numeric operations
        mock_redis_instance = MagicMock()
        mock_redis_instance.ping.return_value = True
        mock_redis_instance.get.return_value = None
        mock_redis_instance.set.return_value = True
        mock_redis_instance.delete.return_value = 1
        mock_redis_instance.exists.return_value = 0
        mock_redis_instance.expire.return_value = True
        mock_redis_instance.ttl.return_value = 3600
        mock_redis_instance.incr.return_value = 1
        mock_redis_instance.hset.return_value = 1
        mock_redis_instance.hget.return_value = None
        mock_redis_instance.hgetall.return_value = {}
        mock_redis_instance.hdel.return_value = 1
        # Fix comparison operations for rate limiting
        mock_redis_instance.__gt__ = MagicMock(return_value=False)
        mock_redis_instance.__lt__ = MagicMock(return_value=True)
        mock_redis_instance.__ge__ = MagicMock(return_value=False)
        mock_redis_instance.__le__ = MagicMock(return_value=True)
        
        # Mock pipeline
        mock_pipeline = MagicMock()
        mock_pipeline.execute.return_value = []
        mock_redis_instance.pipeline.return_value = mock_pipeline
        
        # Mock info
        mock_redis_instance.info.return_value = {"redis_version": "6.0.0"}
        
        mock_redis_class.return_value = mock_redis_instance
        mock_redis_from_url.return_value = mock_redis_instance
        
        # Mock JWT verification for authenticated tests
        mock_verify_token.return_value = MagicMock(
            user_id="test-user-id",
            username="testuser",
            email="test@example.com"
        )
        mock_is_revoked.return_value = False
        
        # Mock user service for authentication
        mock_user_service_instance = MagicMock()
        mock_user_service_instance.get_user_by_id = AsyncMock(return_value=MagicMock(
            id="test-user-id",
            username="testuser", 
            email="test@example.com",
            is_active=True
        ))
        mock_user_service.return_value = mock_user_service_instance
        
        yield {
            'redis': mock_redis_instance,
            'jwt_verify': mock_verify_token,
            'user_service': mock_user_service_instance
        }