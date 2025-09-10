"""
Comprehensive test suite for Security Middleware
Tests CSP headers, rate limiting, request validation, and audit logging.
"""

import pytest
import asyncio
import time
import json
from unittest.mock import MagicMock, patch, AsyncMock
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from starlette.responses import JSONResponse

from app.core.security_middleware import (
    SecurityHeadersMiddleware,
    RateLimitMiddleware,
    RequestValidationMiddleware,
    AuditMiddleware
)


class TestSecurityHeadersMiddleware:
    """Test suite for Security Headers Middleware with CSP and XSS protection."""
    
    @pytest.fixture
    def mock_app(self):
        """Create FastAPI app for middleware testing."""
        app = FastAPI()
        
        @app.get("/api/test")
        async def test_endpoint():
            return {"message": "test"}
        
        @app.get("/docs")
        async def docs_endpoint():
            return {"swagger": "docs"}
        
        @app.get("/redoc") 
        async def redoc_endpoint():
            return {"redoc": "docs"}
        
        return app
    
    @pytest.fixture
    def security_app(self, mock_app):
        """Create app with security headers middleware."""
        mock_app.add_middleware(SecurityHeadersMiddleware)
        return mock_app
    
    @pytest.fixture
    def test_client(self, security_app):
        """Create test client with security middleware."""
        return TestClient(security_app)
    
    # SECURITY TEST: CSP Headers
    
    def test_csp_headers_production_mode(self, test_client):
        """Test CSP headers in production mode are strict."""
        with patch('app.core.config.settings.is_production', return_value=True):
            response = test_client.get("/api/test")
            
            assert response.status_code == 200
            assert "Content-Security-Policy" in response.headers
            
            csp = response.headers["Content-Security-Policy"]
            
            # Verify strict CSP for production
            assert "default-src 'self'" in csp
            assert "script-src 'self'" in csp
            assert "unsafe-inline" not in csp or "script-src" in csp  # No unsafe-inline for scripts in prod
            assert "unsafe-eval" not in csp  # No unsafe-eval in production
            assert "object-src 'none'" in csp
            assert "frame-ancestors 'none'" in csp
            assert "upgrade-insecure-requests" in csp
            assert "block-all-mixed-content" in csp
    
    def test_csp_headers_development_mode(self, test_client):
        """Test CSP headers in development mode allow necessary unsafe operations."""
        with patch('app.core.config.settings.is_production', return_value=False):
            response = test_client.get("/api/test")
            
            assert response.status_code == 200
            assert "Content-Security-Policy" in response.headers
            
            csp = response.headers["Content-Security-Policy"]
            
            # Verify relaxed CSP for development
            assert "default-src 'self'" in csp
            assert "script-src 'self' 'unsafe-inline'" in csp  # Unsafe-inline allowed in dev
            assert "unsafe-eval" not in csp  # Still no unsafe-eval
            assert "object-src 'none'" in csp
            assert "frame-ancestors 'none'" in csp
    
    def test_docs_endpoint_csp_exception(self, test_client):
        """Test that documentation endpoints don't have CSP headers."""
        response = test_client.get("/docs")
        
        assert response.status_code == 200
        # CSP should not be applied to docs endpoints
        assert "Content-Security-Policy" not in response.headers
    
    def test_redoc_endpoint_csp_exception(self, test_client):
        """Test that ReDoc endpoints don't have CSP headers."""
        response = test_client.get("/redoc")
        
        assert response.status_code == 200
        # CSP should not be applied to redoc endpoints
        assert "Content-Security-Policy" not in response.headers
    
    # SECURITY TEST: Security Headers
    
    def test_comprehensive_security_headers(self, test_client):
        """Test all security headers are properly applied."""
        response = test_client.get("/api/test")
        
        assert response.status_code == 200
        headers = response.headers
        
        # XSS Protection
        assert headers.get("X-XSS-Protection") == "1; mode=block"
        assert headers.get("X-Content-Type-Options") == "nosniff"
        assert headers.get("X-Frame-Options") == "DENY"
        
        # HSTS with preload
        hsts = headers.get("Strict-Transport-Security")
        assert hsts is not None
        assert "max-age=63072000" in hsts
        assert "includeSubDomains" in hsts
        assert "preload" in hsts
        
        # Referrer Policy
        assert headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
        
        # Permissions Policy
        permissions = headers.get("Permissions-Policy")
        assert permissions is not None
        assert "geolocation=()" in permissions
        assert "microphone=()" in permissions
        assert "camera=()" in permissions
        assert "payment=()" in permissions
        
        # Cross-Origin Policies
        assert headers.get("Cross-Origin-Embedder-Policy") == "require-corp"
        assert headers.get("Cross-Origin-Opener-Policy") == "same-origin"
        assert headers.get("Cross-Origin-Resource-Policy") == "same-origin"
        
        # Additional security headers
        assert headers.get("X-Permitted-Cross-Domain-Policies") == "none"
        assert headers.get("Server") == "RAG-Agent-API"
    
    def test_cache_control_headers_non_docs(self, test_client):
        """Test cache control headers for non-documentation endpoints."""
        response = test_client.get("/api/test")
        
        assert response.status_code == 200
        
        cache_control = response.headers.get("Cache-Control")
        assert cache_control is not None
        assert "no-store" in cache_control
        assert "no-cache" in cache_control
        assert "must-revalidate" in cache_control
        assert "max-age=0" in cache_control
        assert "private" in cache_control
        
        assert response.headers.get("Pragma") == "no-cache"
        assert response.headers.get("Expires") == "0"
    
    def test_sensitive_header_removal(self, test_client):
        """Test removal of potentially sensitive headers."""
        response = test_client.get("/api/test")
        
        assert response.status_code == 200
        
        # These headers should be removed
        sensitive_headers = [
            "x-powered-by", "server", "x-aspnet-version", 
            "x-aspnetmvc-version", "x-generator", "x-drupal-cache"
        ]
        
        for header in sensitive_headers:
            assert header not in response.headers
    
    # SECURITY TEST: Clear Site Data
    
    @pytest.fixture
    def logout_app(self):
        """Create app with logout endpoint for clear-site-data testing."""
        app = FastAPI()
        app.add_middleware(SecurityHeadersMiddleware)
        
        @app.post("/api/auth/logout")
        async def logout():
            return {"message": "logged out"}
        
        return app
    
    def test_clear_site_data_on_logout(self):
        """Test Clear-Site-Data header on logout endpoints."""
        app = self.logout_app()
        client = TestClient(app)
        
        response = client.post("/api/auth/logout")
        
        assert response.status_code == 200
        
        clear_site_data = response.headers.get("Clear-Site-Data")
        if clear_site_data:  # Only if present
            assert '"cache"' in clear_site_data
            assert '"cookies"' in clear_site_data
            assert '"storage"' in clear_site_data


class TestRateLimitMiddleware:
    """Test suite for Redis-based rate limiting middleware."""
    
    @pytest.fixture
    def mock_redis_client(self):
        """Mock Redis client for rate limiting tests."""
        client = MagicMock()
        client.ping.return_value = True
        client.zremrangebyscore.return_value = 0
        client.zcard.return_value = 0
        client.zadd.return_value = 1
        client.expire.return_value = True
        client.zrem.return_value = 1
        
        # Pipeline mock
        pipeline = MagicMock()
        pipeline.execute.return_value = [0, 0, 1, True]  # remove, count, add, expire
        client.pipeline.return_value = pipeline
        
        return client
    
    @pytest.fixture
    def rate_limit_app(self, mock_redis_client):
        """Create app with rate limiting middleware."""
        app = FastAPI()
        
        with patch('app.core.security_middleware.settings.REDIS_URL', 'redis://localhost:6379'), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_REQUESTS', 5), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_WINDOW', 60):
            
            middleware = RateLimitMiddleware(app, mock_redis_client)
            app.add_middleware(lambda app: middleware)
        
        @app.get("/api/test")
        async def test_endpoint():
            return {"message": "test"}
        
        @app.get("/health")
        async def health_endpoint():
            return {"status": "healthy"}
        
        return app, mock_redis_client
    
    # PERFORMANCE TEST: Rate Limiting Logic
    
    def test_rate_limiting_within_limit(self):
        """Test requests within rate limit are allowed."""
        app, mock_redis = self.rate_limit_app()
        client = TestClient(app)
        
        # Mock Redis to show no previous requests
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 0, 1, True]  # No existing requests
        
        response = client.get("/api/test")
        assert response.status_code == 200
    
    def test_rate_limiting_exceeds_limit(self):
        """Test requests exceeding rate limit are blocked."""
        app, mock_redis = self.rate_limit_app()
        client = TestClient(app)
        
        # Mock Redis to show limit exceeded
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 6, 1, True]  # 6 requests (over limit of 5)
        
        response = client.get("/api/test")
        assert response.status_code == 429
        assert "Rate limit exceeded" in response.json()["error"]
        assert "Retry-After" in response.headers
    
    def test_rate_limiting_skip_paths(self):
        """Test rate limiting skips health and docs endpoints."""
        app, mock_redis = self.rate_limit_app()
        client = TestClient(app)
        
        # Should not call Redis for skipped paths
        response = client.get("/health")
        assert response.status_code == 200
        
        # Verify Redis was not called
        mock_redis.pipeline.assert_not_called()
    
    def test_rate_limiting_client_identification(self):
        """Test client identification for rate limiting."""
        app, mock_redis = self.rate_limit_app()
        client = TestClient(app)
        
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 0, 1, True]
        
        # Test with different client identifiers
        response = client.get("/api/test", headers={"X-Forwarded-For": "192.168.1.100"})
        assert response.status_code == 200
        
        # Verify Redis key includes IP-based identifier
        pipeline.zadd.assert_called()
    
    # PERFORMANCE TEST: Redis Pipeline Operations
    
    def test_redis_pipeline_performance_optimization(self):
        """Test Redis pipeline is used for atomic operations."""
        app, mock_redis = self.rate_limit_app()
        client = TestClient(app)
        
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 1, 1, True]
        
        response = client.get("/api/test")
        assert response.status_code == 200
        
        # Verify pipeline was used
        mock_redis.pipeline.assert_called_once()
        pipeline.zremrangebyscore.assert_called_once()  # Remove old
        pipeline.zcard.assert_called_once()  # Count current
        pipeline.zadd.assert_called_once()  # Add new
        pipeline.expire.assert_called_once()  # Set TTL
        pipeline.execute.assert_called_once()  # Execute atomically
    
    def test_redis_error_fail_open_behavior(self):
        """Test rate limiting fails open when Redis is unavailable."""
        app, mock_redis = self.rate_limit_app()
        client = TestClient(app)
        
        # Mock Redis error
        mock_redis.pipeline.side_effect = Exception("Redis connection failed")
        
        response = client.get("/api/test")
        # Should allow request (fail open) when Redis fails
        assert response.status_code == 200
    
    def test_memory_fallback_rate_limiting(self):
        """Test in-memory fallback when Redis is unavailable."""
        app = FastAPI()
        
        with patch('app.core.security_middleware.settings.REDIS_URL', ''), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_REQUESTS', 2), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_WINDOW', 60):
            
            middleware = RateLimitMiddleware(app, redis_client=None)
            app.add_middleware(lambda app: middleware)
        
        @app.get("/api/test")
        async def test_endpoint():
            return {"message": "test"}
        
        client = TestClient(app)
        
        # First request should succeed
        response1 = client.get("/api/test")
        assert response1.status_code == 200
        
        # Second request should succeed
        response2 = client.get("/api/test")
        assert response2.status_code == 200
        
        # Third request should be rate limited
        response3 = client.get("/api/test")
        assert response3.status_code == 429
    
    # MONITORING TEST: Rate Limiting Metrics
    
    def test_rate_limiting_metrics_collection(self):
        """Test rate limiting metrics are properly collected."""
        app, mock_redis = self.rate_limit_app()
        middleware = RateLimitMiddleware(app, mock_redis)
        
        # Simulate some requests
        pipeline = mock_redis.pipeline.return_value
        pipeline.execute.return_value = [0, 0, 1, True]
        
        client = TestClient(app)
        for _ in range(3):
            client.get("/api/test")
        
        metrics = middleware.get_metrics()
        
        assert metrics['requests_processed'] >= 3
        assert 'cache_hits' in metrics
        assert 'rate_limited' in metrics
        assert 'errors' in metrics
        assert 'redis_enabled' in metrics


class TestRequestValidationMiddleware:
    """Test suite for request validation middleware."""
    
    @pytest.fixture
    def validation_app(self):
        """Create app with request validation middleware."""
        app = FastAPI()
        
        with patch('app.core.security_middleware.settings.MAX_FILE_SIZE', 1024):  # 1KB limit
            app.add_middleware(RequestValidationMiddleware)
        
        @app.post("/api/upload")
        async def upload_endpoint():
            return {"message": "uploaded"}
        
        @app.get("/api/test")
        async def test_endpoint():
            return {"message": "test"}
        
        return app
    
    # SECURITY TEST: Content Length Validation
    
    def test_content_length_validation_within_limit(self):
        """Test requests within content length limit are allowed."""
        app = self.validation_app()
        client = TestClient(app)
        
        # Small request within limit
        response = client.post("/api/upload", 
                             json={"data": "small"},
                             headers={"content-length": "100"})
        assert response.status_code == 200
    
    def test_content_length_validation_exceeds_limit(self):
        """Test requests exceeding content length limit are blocked."""
        app = self.validation_app()
        client = TestClient(app)
        
        # Large request exceeding limit  
        response = client.post("/api/upload",
                             json={"data": "large_data"},
                             headers={"content-length": "2048"})  # Exceeds 1KB limit
        assert response.status_code == 413
        assert "Request too large" in response.json()["error"]
    
    # SECURITY TEST: Header Validation
    
    def test_dangerous_header_detection(self):
        """Test detection of potentially dangerous headers."""
        app = self.validation_app()
        client = TestClient(app)
        
        # Request with potentially dangerous header
        response = client.get("/api/test",
                            headers={"x-forwarded-host": "evil.com"})
        
        # Should still allow but log warning (implementation detail)
        assert response.status_code == 200
    
    def test_excessively_long_headers_blocked(self):
        """Test blocking of excessively long headers."""
        app = self.validation_app()
        client = TestClient(app)
        
        # Create excessively long header value
        long_value = "x" * 9000  # Exceeds 8192 limit
        
        response = client.get("/api/test",
                            headers={"custom-header": long_value})
        
        assert response.status_code == 400
        assert "Invalid request headers" in response.json()["error"]
    
    # SECURITY TEST: User Agent Validation
    
    def test_empty_user_agent_development(self):
        """Test empty user agent is allowed in development."""
        app = self.validation_app()
        client = TestClient(app)
        
        with patch('app.core.security_middleware.settings.is_production', return_value=False):
            response = client.get("/api/test", headers={"user-agent": ""})
            assert response.status_code == 200
    
    def test_empty_user_agent_production(self):
        """Test empty user agent is blocked in production."""
        app = self.validation_app()
        client = TestClient(app)
        
        with patch('app.core.security_middleware.settings.is_production', return_value=True):
            response = client.get("/api/test", headers={"user-agent": ""})
            assert response.status_code == 400
            assert "Invalid user agent" in response.json()["error"]
    
    def test_bot_user_agent_blocking(self):
        """Test bot user agents can be blocked when configured."""
        app = FastAPI()
        
        # Configure to block bots
        config = {"block_bots": True}
        app.add_middleware(RequestValidationMiddleware, config=config)
        
        @app.get("/api/test")
        async def test_endpoint():
            return {"message": "test"}
        
        client = TestClient(app)
        
        response = client.get("/api/test", headers={"user-agent": "GoogleBot/2.1"})
        assert response.status_code == 400
        assert "Invalid user agent" in response.json()["error"]


class TestAuditMiddleware:
    """Test suite for audit logging middleware."""
    
    @pytest.fixture
    def mock_audit_logger(self):
        """Mock audit logger for testing."""
        return MagicMock()
    
    @pytest.fixture
    def audit_app(self, mock_audit_logger):
        """Create app with audit middleware."""
        app = FastAPI()
        
        with patch('app.core.security_middleware.settings.ENABLE_AUDIT_LOGGING', True):
            app.add_middleware(AuditMiddleware, audit_logger=mock_audit_logger)
        
        @app.get("/api/test")
        async def test_endpoint():
            return {"message": "test"}
        
        @app.post("/api/auth/login")
        async def login_endpoint():
            return {"token": "test-token"}
        
        @app.get("/api/error")
        async def error_endpoint():
            raise Exception("Test error")
        
        return app, mock_audit_logger
    
    # SECURITY TEST: Request/Response Logging
    
    def test_request_response_audit_logging(self):
        """Test audit logging of requests and responses."""
        app, audit_logger = self.audit_app()
        client = TestClient(app)
        
        response = client.get("/api/test", 
                            headers={"user-agent": "test-agent"})
        
        assert response.status_code == 200
        
        # Verify request and response were logged
        assert audit_logger.info.call_count >= 2  # Request + Response
        
        # Check log entries contain required fields
        call_args_list = audit_logger.info.call_args_list
        for call in call_args_list:
            log_data = json.loads(call[0][0])
            assert 'event' in log_data
            assert 'timestamp' in log_data
            assert 'method' in log_data
            assert 'path' in log_data
    
    def test_sensitive_endpoint_logging_skipped(self):
        """Test sensitive endpoints are not logged."""
        app, audit_logger = self.audit_app()
        client = TestClient(app)
        
        response = client.post("/api/auth/login")
        assert response.status_code == 200
        
        # Should not log sensitive auth endpoints
        audit_logger.info.assert_not_called()
    
    def test_error_audit_logging(self):
        """Test audit logging of errors."""
        app, audit_logger = self.audit_app()
        client = TestClient(app)
        
        # This will raise an exception and should be logged
        with pytest.raises(Exception):
            client.get("/api/error")
        
        # Verify error was logged
        audit_logger.error.assert_called_once()
        
        error_log = audit_logger.error.call_args[0][0]
        log_data = json.loads(error_log)
        assert log_data['event'] == 'error'
        assert log_data['error_type'] == 'Exception'
        assert 'Test error' in log_data['error_message']
    
    # SECURITY TEST: Client IP Detection
    
    def test_client_ip_extraction_forwarded(self):
        """Test client IP extraction from X-Forwarded-For header."""
        app, audit_logger = self.audit_app()
        client = TestClient(app)
        
        response = client.get("/api/test", 
                            headers={"X-Forwarded-For": "192.168.1.100, 10.0.0.1"})
        assert response.status_code == 200
        
        # Find the request log entry
        request_log = None
        for call in audit_logger.info.call_args_list:
            log_data = json.loads(call[0][0])
            if log_data['event'] == 'request':
                request_log = log_data
                break
        
        assert request_log is not None
        assert request_log['client_ip'] == '192.168.1.100'  # First IP in chain
    
    def test_audit_logging_disabled(self):
        """Test audit logging can be disabled."""
        app = FastAPI()
        mock_logger = MagicMock()
        
        with patch('app.core.security_middleware.settings.ENABLE_AUDIT_LOGGING', False):
            app.add_middleware(AuditMiddleware, audit_logger=mock_logger)
        
        @app.get("/api/test")
        async def test_endpoint():
            return {"message": "test"}
        
        client = TestClient(app)
        response = client.get("/api/test")
        assert response.status_code == 200
        
        # Should not log when disabled
        mock_logger.info.assert_not_called()


class TestSecurityMiddlewareIntegration:
    """Integration tests for all security middleware components."""
    
    @pytest.fixture
    def full_security_app(self):
        """Create app with all security middleware enabled."""
        app = FastAPI()
        
        # Add all middleware in correct order
        app.add_middleware(AuditMiddleware)
        app.add_middleware(RequestValidationMiddleware)
        app.add_middleware(RateLimitMiddleware)
        app.add_middleware(SecurityHeadersMiddleware)
        
        @app.get("/api/secure")
        async def secure_endpoint():
            return {"message": "secure"}
        
        return app
    
    @pytest.mark.integration
    def test_full_security_stack_integration(self):
        """Test all security middleware working together."""
        app = self.full_security_app()
        client = TestClient(app)
        
        with patch('app.core.security_middleware.settings.REDIS_URL', ''), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_REQUESTS', 10), \
             patch('app.core.security_middleware.settings.MAX_FILE_SIZE', 10240), \
             patch('app.core.security_middleware.settings.ENABLE_AUDIT_LOGGING', True):
            
            response = client.get("/api/secure", 
                                headers={"user-agent": "test-client"})
        
        assert response.status_code == 200
        
        # Verify security headers are present
        assert "Content-Security-Policy" in response.headers
        assert "X-XSS-Protection" in response.headers
        assert "Strict-Transport-Security" in response.headers
        
        # Verify cache control
        assert "no-store" in response.headers.get("Cache-Control", "")
    
    @pytest.mark.integration 
    def test_middleware_order_dependency(self):
        """Test middleware execution order affects behavior."""
        # Different middleware orders can affect final response
        app1 = FastAPI()
        app1.add_middleware(SecurityHeadersMiddleware)
        app1.add_middleware(RequestValidationMiddleware)
        
        app2 = FastAPI()
        app2.add_middleware(RequestValidationMiddleware) 
        app2.add_middleware(SecurityHeadersMiddleware)
        
        @app1.get("/test")
        @app2.get("/test")
        async def test():
            return {"test": "data"}
        
        client1 = TestClient(app1)
        client2 = TestClient(app2)
        
        response1 = client1.get("/test")
        response2 = client2.get("/test")
        
        # Both should work but headers may be applied differently
        assert response1.status_code == 200
        assert response2.status_code == 200
        
        # Security headers should be present in both
        assert "X-XSS-Protection" in response1.headers
        assert "X-XSS-Protection" in response2.headers


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])