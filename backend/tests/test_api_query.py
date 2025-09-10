"""
Tests para app/api/query.py
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock, AsyncMock

@pytest.fixture
def client(authenticated_client):
    # Use authenticated client for all query tests
    return authenticated_client

@pytest.fixture
def mock_agent_service():
    """Mock del servicio de agente"""
    with patch('app.api.query.get_agent_service') as mock:
        service = MagicMock()
        service.process_query = AsyncMock(return_value=(
            "Respuesta de prueba",
            {"agent_used": "test_agent", "confidence": 0.95}
        ))
        mock.return_value = service
        yield service

def test_process_query_success(client, mock_agent_service):
    """Procesamiento exitoso de query"""
    response = client.auth_post("/api/query", json={"query": "¿Cuál es la normativa aplicable?"})
    assert response.status_code == 200
    data = response.json()
    assert "response" in data
    assert "query_id" in data
    assert "timestamp" in data
    assert data["query"] == "¿Cuál es la normativa aplicable?"

def test_process_query_empty(client):
    """Query vacía -> 422/400"""
    response = client.auth_post("/api/query", json={"query": ""})
    assert response.status_code in [422, 400]

def test_process_query_with_documents(client, mock_agent_service):
    """Query con documentos"""
    response = client.auth_post(
        "/api/query/with-documents",
        json={
            "query": "Analiza este documento",
            "documents": [{
                "name": "test.pdf",
                "type": "application/pdf",
                "content": "VGVzdCBjb250ZW50",
                "size": 1024
            }]
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert "response" in data
    assert "query_id" in data

def test_process_query_service_error(client):
    """Fallo en servicio -> 500"""
    with patch('app.api.query.get_agent_service') as mock:
        service = MagicMock()
        service.process_query = AsyncMock(side_effect=Exception("Service error"))
        mock.return_value = service
        response = client.auth_post("/api/query", json={"query": "Test query"})
        assert response.status_code == 500
        assert "Error al procesar" in response.json()["detail"]
