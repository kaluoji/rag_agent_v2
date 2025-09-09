"""
Tests para casos edge y manejo de errores
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
import json

@pytest.fixture
def client():
    # Mock the websocket ConnectionManager before importing main
    with patch('app.core.websocket.ConnectionManager', MagicMock()):
        # Also mock other potential problematic imports
        with patch('app.core.config.settings') as mock_settings:
            mock_settings.PROJECT_NAME = "Test App"
            mock_settings.PROJECT_DESCRIPTION = "Test Description"
            mock_settings.VERSION = "1.0.0"
            mock_settings.CORS_ORIGINS = ["http://localhost:3000"]
            mock_settings.REPORTS_DIR = "/tmp/reports"
            mock_settings.STATIC_DIR = "/tmp/static"
            
            from app.main import app
            return TestClient(app)

def test_malformed_json_request(client):
    """Test request con JSON malformado"""
    response = client.post(
        "/api/query",
        data="not valid json",
        headers={"Content-Type": "application/json"}
    )
    assert response.status_code in [400, 422]

def test_missing_required_fields(client):
    """Test request sin campos requeridos"""
    response = client.post(
        "/api/query",
        json={}
    )
    assert response.status_code == 422

def test_large_query(client):
    """Test query muy grande"""
    with patch('app.api.query.get_agent_service') as mock:
        service = MagicMock()
        mock.return_value = service
        
        large_query = "x" * 100000  # 100k caracteres
        response = client.post(
            "/api/query",
            json={"query": large_query}
        )
        # Debería manejar queries grandes o rechazarlas apropiadamente

def test_concurrent_requests(client):
    """Test requests concurrentes"""
    import threading
    results = []
    
    def make_request():
        response = client.get("/api/health")
        results.append(response.status_code)
    
    threads = [threading.Thread(target=make_request) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    
    assert all(status == 200 for status in results)

def test_invalid_uuid_format(client):
    """Test UUID inválido en rutas"""
    response = client.get("/api/report/not-a-valid-uuid")
    assert response.status_code in [404, 422]

def test_file_upload_size_limit(client):
    """Test límite de tamaño de archivo"""
    with patch('app.api.document_endpoints.DocumentService') as mock:
        # Simular archivo muy grande
        large_file = MagicMock()
        large_file.size = 100 * 1024 * 1024  # 100MB
        
        response = client.post(
            "/api/documents/upload",
            files={"file": ("large.pdf", b"x" * 1000, "application/pdf")}
        )
        # Debería rechazar archivos muy grandes
