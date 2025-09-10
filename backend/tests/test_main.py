"""
Tests para app/main.py
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

@pytest.fixture
def client():
    # Global patches are already active from conftest.py
    from app.main import app
    return TestClient(app)

def test_root_endpoint(client):
    """Test del endpoint raíz"""
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "Bienvenido a la API de AgentIA"}

def test_api_test_endpoint(client):
    """Test del endpoint de prueba"""
    response = client.get("/api/test")
    assert response.status_code == 200
    assert response.json() == {"message": "Conexión exitosa con el backend"}

def test_cors_middleware_configured(mock_settings):
    """Test que CORS está configurado"""
    from app.main import app
    assert len(app.user_middleware) > 0

def test_websocket_endpoint():
    """Test del endpoint WebSocket"""
    from app.main import app
    routes = [route.path for route in app.routes]
    assert "/ws/report" in routes

def test_401_for_protected_api_routes(client):
    """Rutas API protegidas inexistentes devuelven 401 sin autenticación"""
    response = client.get("/api/nonexistent")
    # La ruta no existe pero está protegida, entonces devuelve 401 por falta de auth
    assert response.status_code == 401
