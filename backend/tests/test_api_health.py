"""
Tests para app/api/health.py
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock, MagicMock

@pytest.fixture
def client():
    # Global patches are already active from conftest.py
    from app.main import app
    return TestClient(app)

def test_health_check_success(client):
    """Test health check exitoso"""
    with patch('app.api.health.get_health_check', new_callable=AsyncMock) as mock_health:
        mock_health.return_value = {
            "status": "healthy",
            "timestamp": 1234567890,
            "checks": {"database": "healthy", "redis": "healthy"}
        }
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"

def test_health_check_with_details(client):
    """Test health check con detalles"""
    with patch('app.api.health.get_health_check', new_callable=AsyncMock) as mock_health:
        mock_health.return_value = {
            "status": "healthy",
            "timestamp": 1234567890,
            "checks": {"database": "healthy", "redis": "healthy"},
            "details": {"uptime": 1000}
        }
        response = client.get("/api/health?details=true")
        assert response.status_code == 200

def test_readiness_check(client):
    """Test readiness"""
    with patch('app.api.health.get_readiness_check', new_callable=AsyncMock) as mock_ready:
        mock_ready.return_value = {"status": "healthy", "timestamp": 1234567890}
        response = client.get("/api/ready")
        assert response.status_code == 200

def test_liveness_check(client):
    """Test liveness"""
    with patch('app.api.health.get_liveness_check', new_callable=AsyncMock) as mock_live:
        mock_live.return_value = {"status": "healthy", "timestamp": 1234567890}
        response = client.get("/api/live")
        assert response.status_code == 200

def test_version_endpoint(client):
    """Test version endpoint"""
    response = client.get("/api/version")
    assert response.status_code == 200
    data = response.json()
    assert "version" in data
    assert "name" in data
    assert "environment" in data
