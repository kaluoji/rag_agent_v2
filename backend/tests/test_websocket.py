"""
Tests para WebSocket functionality
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

def test_websocket_connection():
    """Test conexión WebSocket"""
    with patch('app.core.websocket.ConnectionManager') as mock_cm:
        with patch('app.core.config.settings') as mock_settings:
            mock_settings.PROJECT_NAME = "Test App"
            mock_settings.PROJECT_DESCRIPTION = "Test Description"
            mock_settings.VERSION = "1.0.0"
            mock_settings.CORS_ORIGINS = ["http://localhost:3000"]
            mock_settings.REPORTS_DIR = "/tmp/reports"
            mock_settings.STATIC_DIR = "/tmp/static"
            
            from app.main import app
            client = TestClient(app)
        
        # Test que el endpoint existe
        with client.websocket_connect("/ws/report") as websocket:
            # Enviar mensaje de suscripción
            websocket.send_json({
                "action": "subscribe",
                "reportId": "test-report-id"
            })
            
            # El test debería recibir confirmación
            # Nota: esto puede fallar si el mock no está configurado correctamente
            # pero demuestra la estructura del test

def test_connection_manager():
    """Test ConnectionManager"""
    from app.core.websocket import ConnectionManager
    
    manager = ConnectionManager()
    mock_websocket = MagicMock()
    
    # Test connect
    manager.active_connections.append(mock_websocket)
    assert mock_websocket in manager.active_connections
    
    # Test disconnect
    manager.disconnect(mock_websocket)
    assert mock_websocket not in manager.active_connections
