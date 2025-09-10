"""
Tests para app/api/report.py
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock, AsyncMock
import uuid

@pytest.fixture
def client(authenticated_client):
    # Use authenticated client for all report tests
    return authenticated_client

@pytest.fixture
def mock_report_service():
    with patch('app.api.report.get_report_service') as mock:
        service = MagicMock()
        service.generate_report = AsyncMock()
        service.get_report_info = AsyncMock()
        service.get_report_html = AsyncMock(return_value="<html><body>OK</body></html>")
        mock.return_value = service
        yield service

def test_generate_report(client, mock_report_service):
    """Generación de reporte"""
    with patch('app.api.report.get_agent_service'):
        response = client.auth_post(
            "/api/report/generate",
            json={"query": "Genera un reporte de normativas", "format": "docx"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "report_id" in data
        assert data["status"] == "generating"

def test_get_report_status_ready(client, mock_report_service):
    """Estado del reporte listo"""
    report_id = uuid.uuid4()
    mock_report_service.get_report_info.return_value = {
        "report_id": str(report_id),
        "status": "ready",
        "query": "Test query",
        "timestamp": "2024-01-01T00:00:00"
    }
    resp = client.auth_get(f"/api/report/{report_id}")
    assert resp.status_code == 200

def test_get_report_status_not_found(client, mock_report_service):
    """Reporte no encontrado"""
    report_id = uuid.uuid4()
    mock_report_service.get_report_info.return_value = None
    resp = client.auth_get(f"/api/report/{report_id}")
    assert resp.status_code == 404

def test_preview_report_html(client, mock_report_service):
    """Preview HTML del reporte"""
    report_id = uuid.uuid4()
    resp = client.auth_get(f"/api/report/preview/{report_id}")
    assert resp.status_code == 200
    assert "html" in resp.text.lower()
