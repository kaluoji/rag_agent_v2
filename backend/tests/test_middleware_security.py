"""
Tests para middleware de seguridad
"""
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, patch

def test_security_headers_middleware():
    """Test middleware de headers de seguridad"""
    from app.core.security_middleware import SecurityHeadersMiddleware
    
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)
    
    @app.get("/test")
    async def test_endpoint():
        return {"message": "test"}
    
    client = TestClient(app)
    response = client.get("/test")
    
    assert "X-Content-Type-Options" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "X-Frame-Options" in response.headers

def test_rate_limit_middleware():
    """Test middleware de rate limiting"""
    from app.core.security_middleware import RateLimitMiddleware
    
    with patch('redis.from_url') as mock_redis:
        mock_client = MagicMock()
        mock_redis.return_value = mock_client
        mock_pipeline = MagicMock()
        mock_client.pipeline.return_value = mock_pipeline
        mock_pipeline.execute.return_value = [None, 1, None, None]
        
        app = FastAPI()
        app.add_middleware(RateLimitMiddleware, redis_client=mock_client)
        
        @app.get("/test")
        async def test_endpoint():
            return {"message": "test"}
        
        client = TestClient(app)
        response = client.get("/test")
        
        assert response.status_code == 200

def test_audit_middleware():
    """Test middleware de auditoría"""
    from app.core.security_middleware import AuditMiddleware
    
    with patch('app.core.security_middleware.get_audit_service') as mock_audit:
        mock_service = MagicMock()
        mock_audit.return_value = mock_service
        
        app = FastAPI()
        app.add_middleware(AuditMiddleware)
        
        @app.get("/test")
        async def test_endpoint():
            return {"message": "test"}
        
        client = TestClient(app)
        response = client.get("/test")
        
        assert response.status_code == 200
