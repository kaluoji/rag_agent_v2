"""
Comprehensive security tests for external API integrations.
Tests all security improvements while maintaining compatibility with existing test patterns.
"""

import pytest
import asyncio
import json
import hmac
import hashlib
import time
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock
from fastapi.testclient import TestClient
from fastapi import FastAPI, HTTPException
import httpx
import redis

from app.main import app
from app.core.secrets_manager import SecureSecretsManager, get_secret, set_secret
from app.services.http_client_service import (
    SecureHTTPClient, CircuitBreaker, ExternalAPIClients,
    APIRateLimitExceeded, APISecurityError, CircuitBreakerOpen
)
from app.core.security_middleware import ExternalAPIRateLimitMiddleware, ExternalAPIAuditMiddleware
from app.api.webhook_endpoints import WebhookValidator, webhook_validator, WebhookPayload
from app.auth.models import User, Permission, UserRole
from app.core.config import settings


class TestSecureSecretsManager:
    """Test secure secrets management functionality"""
    
    def test_secrets_manager_initialization(self):
        """Test secrets manager initialization"""
        manager = SecureSecretsManager()
        
        assert manager is not None
        assert manager._cache is not None
        assert manager._cipher is not None
    
    def test_secret_encryption_decryption(self):
        """Test secret encryption and decryption"""
        manager = SecureSecretsManager()
        test_secret = "test-secret-value-123"
        
        # Test encryption
        encrypted = manager._encrypt_secret(test_secret)
        assert encrypted != test_secret
        assert isinstance(encrypted, str)
        
        # Test decryption
        decrypted = manager._decrypt_secret(encrypted)
        assert decrypted == test_secret
    
    def test_secret_caching(self):
        """Test secret caching functionality"""
        manager = SecureSecretsManager()
        test_secret = "cached-secret-123"
        
        # Set secret
        success = manager.set_secret("test_secret", test_secret, ttl=60)
        assert success
        
        # Get secret (should hit cache)
        retrieved = manager.get_secret("test_secret")
        assert retrieved == test_secret
        
        # Check access log
        access_log = manager.get_access_log(limit=5)
        assert len(access_log) > 0
        assert any(entry["access_type"] in ["stored", "stored_local"] for entry in access_log)
    
    def test_secret_fallback_to_env(self):
        """Test fallback to environment variables"""
        manager = SecureSecretsManager()
        
        # Mock settings to have a test value
        with patch.object(settings, 'openai_api_key', 'sk-test123'):
            secret = manager.get_secret('openai_api_key')
            assert secret == 'sk-test123'
    
    def test_secret_rotation(self):
        """Test secret rotation"""
        manager = SecureSecretsManager()
        old_secret = "old-secret-123"
        new_secret = "new-secret-456"
        
        # Set initial secret
        manager.set_secret("rotate_test", old_secret)
        assert manager.get_secret("rotate_test") == old_secret
        
        # Rotate secret
        success = manager.rotate_secret("rotate_test", new_secret)
        assert success
        
        # Verify new secret
        assert manager.get_secret("rotate_test") == new_secret
    
    def test_health_check(self):
        """Test secrets manager health check"""
        manager = SecureSecretsManager()
        health = manager.health_check()
        
        assert "status" in health
        assert "local_cache_size" in health
        assert "redis_available" in health
        assert health["status"] in ["healthy", "degraded"]


class TestSecureHTTPClient:
    """Test secure HTTP client functionality"""
    
    def test_client_initialization(self):
        """Test HTTP client initialization"""
        client = SecureHTTPClient("test_service")
        
        assert client.service_name == "test_service"
        assert client.circuit_breakers == {}
        assert client.rate_limiters == {}
    
    def test_request_validation(self):
        """Test request validation"""
        client = SecureHTTPClient("test")
        
        # Test valid request
        try:
            client._validate_request("https://api.example.com/test", "GET")
        except Exception:
            pytest.fail("Valid request should not raise exception")
        
        # Test blocked host
        client.block_host("blocked.example.com")
        with pytest.raises(APISecurityError):
            client._validate_request("https://blocked.example.com/test", "GET")
        
        # Test whitelist mode
        client.allow_host("allowed.example.com")
        with pytest.raises(APISecurityError):
            client._validate_request("https://other.example.com/test", "GET")
    
    def test_rate_limiting(self):
        """Test rate limiting functionality"""
        client = SecureHTTPClient("test")
        host = "api.example.com"
        
        # Configure low rate limit for testing
        client.configure_rate_limit(host, 2, 60)  # 2 requests per minute
        
        # Should not raise on first two requests
        client._check_rate_limit(host)
        client._check_rate_limit(host)
        
        # Third request should raise
        with pytest.raises(APIRateLimitExceeded):
            client._check_rate_limit(host)
    
    def test_circuit_breaker(self):
        """Test circuit breaker functionality"""
        circuit_breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=1)
        
        def failing_function():
            raise httpx.HTTPError("Test error")
        
        def successful_function():
            return "success"
        
        # Test failures
        with pytest.raises(httpx.HTTPError):
            circuit_breaker.call(failing_function)
        
        with pytest.raises(httpx.HTTPError):
            circuit_breaker.call(failing_function)
        
        # Circuit should be open now
        with pytest.raises(CircuitBreakerOpen):
            circuit_breaker.call(failing_function)
        
        # Test recovery after timeout
        time.sleep(1.1)  # Wait for recovery timeout
        result = circuit_breaker.call(successful_function)
        assert result == "success"
    
    def test_client_stats(self):
        """Test client statistics"""
        client = SecureHTTPClient("test")
        client.configure_rate_limit("example.com", 100, 60)
        client.block_host("blocked.com")
        client.allow_host("allowed.com")
        
        stats = client.get_stats()
        
        assert stats["service_name"] == "test"
        assert "circuit_breakers" in stats
        assert "rate_limiters" in stats
        assert "blocked_hosts" in stats
        assert "allowed_hosts" in stats
        assert "blocked.com" in stats["blocked_hosts"]
        assert "allowed.com" in stats["allowed_hosts"]
    
    @pytest.mark.asyncio
    async def test_external_api_clients(self):
        """Test pre-configured external API clients"""
        openai_client = ExternalAPIClients.get_openai_client()
        supabase_client = ExternalAPIClients.get_supabase_client()
        generic_client = ExternalAPIClients.get_generic_client("test")
        
        assert openai_client.service_name == "openai"
        assert supabase_client.service_name == "supabase"
        assert generic_client.service_name == "test"
        
        # Test stats collection
        all_stats = ExternalAPIClients.get_all_stats()
        assert "openai" in all_stats
        assert "supabase" in all_stats
        assert "test" in all_stats


class TestWebhookValidation:
    """Test webhook validation functionality"""
    
    def test_webhook_validator_initialization(self):
        """Test webhook validator initialization"""
        validator = WebhookValidator()
        
        assert validator is not None
        assert validator.replay_window == 300  # 5 minutes
    
    def test_signature_validation(self):
        """Test HMAC signature validation"""
        validator = WebhookValidator()
        
        # Mock getting webhook secret
        with patch.object(validator, '_get_webhook_secret', return_value='test_secret'):
            payload = b'{"test": "data"}'
            
            # Calculate correct signature
            signature = hmac.new(
                b'test_secret',
                payload,
                hashlib.sha256
            ).hexdigest()
            full_signature = f"sha256={signature}"
            
            # Test valid signature
            assert validator.validate_signature(payload, full_signature, "test_source")
            
            # Test invalid signature
            assert not validator.validate_signature(payload, "sha256=invalid", "test_source")
            
            # Test invalid format
            assert not validator.validate_signature(payload, "invalid_format", "test_source")
    
    def test_replay_protection(self):
        """Test replay attack protection"""
        validator = WebhookValidator()
        
        current_time = int(time.time())
        webhook_id = "test-webhook-123"
        
        # Test valid timestamp and ID
        assert validator.check_replay_protection(webhook_id, current_time)
        
        # Test old timestamp
        old_timestamp = current_time - 400  # Outside 5-minute window
        assert not validator.check_replay_protection("old-webhook", old_timestamp)
        
        # Test duplicate ID (if Redis is available)
        if validator.redis_client:
            # First call should succeed
            assert validator.check_replay_protection("dup-test", current_time)
            # Second call with same ID should fail
            assert not validator.check_replay_protection("dup-test", current_time)
    
    def test_webhook_payload_validation(self):
        """Test webhook payload model validation"""
        # Test valid payload
        payload = WebhookPayload(
            event="test.event",
            data={"key": "value"},
            source="test_source",
            id="webhook-123"
        )
        
        assert payload.event == "test.event"
        assert payload.source == "test_source"
        assert payload.id == "webhook-123"
        assert payload.timestamp is not None
        
        # Test payload without optional fields
        minimal_payload = WebhookPayload(
            event="minimal.event",
            source="test_source"
        )
        
        assert minimal_payload.event == "minimal.event"
        assert minimal_payload.timestamp is not None


class TestSecurityMiddleware:
    """Test security middleware functionality"""
    
    def test_external_api_rate_limit_middleware(self):
        """Test external API rate limiting middleware"""
        middleware = ExternalAPIRateLimitMiddleware(app=Mock())
        
        # Test endpoint detection
        assert middleware._is_external_api_endpoint("/api/query/test")
        assert middleware._is_external_api_endpoint("/api/report/generate")
        assert middleware._is_external_api_endpoint("/api/webhook/receive/github")
        assert not middleware._is_external_api_endpoint("/api/auth/login")
        assert not middleware._is_external_api_endpoint("/docs")
        
        # Test service type detection
        assert middleware._get_service_type("/api/query/test") == "openai"
        assert middleware._get_service_type("/api/webhook/test") == "webhook"
        assert middleware._get_service_type("/api/document/upload") == "supabase"
        assert middleware._get_service_type("/api/other/test") == "default"
    
    def test_external_api_audit_middleware(self):
        """Test external API audit middleware"""
        middleware = ExternalAPIAuditMiddleware(app=Mock())
        
        # Test endpoint detection (should match rate limit middleware)
        assert middleware._is_external_api_endpoint("/api/query/test")
        assert middleware._is_external_api_endpoint("/api/report/generate")
        assert not middleware._is_external_api_endpoint("/api/auth/login")


class TestIntegrationSecurity:
    """Integration tests for security features"""
    
    def setup_method(self):
        """Setup test client"""
        self.client = TestClient(app)
    
    def test_webhook_endpoint_security(self):
        """Test webhook endpoint requires authentication"""
        # Test without authentication
        response = self.client.post(
            "/api/webhook/receive/test",
            json={"event": "test", "source": "test"},
            headers={"x-signature": "sha256=invalid"}
        )
        assert response.status_code == 401  # Should require auth
    
    def test_webhook_signature_validation(self):
        """Test webhook signature validation integration"""
        # This would need a valid JWT token and proper signature
        # Mock or create test user and token for full integration test
        
        payload = {"event": "test.event", "source": "test", "data": {}}
        payload_json = json.dumps(payload, separators=(',', ':')).encode()
        
        # Mock webhook secret
        with patch('app.api.webhook_endpoints.webhook_validator._get_webhook_secret', return_value='test_secret'):
            signature = hmac.new(
                b'test_secret',
                payload_json,
                hashlib.sha256
            ).hexdigest()
            
            # This test would need proper JWT authentication setup
            # response = self.client.post(
            #     "/api/webhook/receive/test",
            #     json=payload,
            #     headers={
            #         "x-signature": f"sha256={signature}",
            #         "Authorization": f"Bearer {valid_jwt_token}"
            #     }
            # )
            # assert response.status_code == 200
    
    def test_secrets_manager_integration(self):
        """Test secrets manager integration"""
        # Test get_secret function
        with patch.object(settings, 'openai_api_key', 'sk-test123'):
            secret = get_secret('openai_api_key')
            assert secret == 'sk-test123'
        
        # Test set_secret function
        success = set_secret('test_integration_secret', 'test_value')
        assert success
        
        retrieved = get_secret('test_integration_secret')
        assert retrieved == 'test_value'


class TestSecurityConfiguration:
    """Test security configuration and settings"""
    
    def test_production_security_validation(self):
        """Test production security requirements"""
        # Mock production environment
        with patch.object(settings, 'ENVIRONMENT', 'production'):
            with patch.object(settings, 'DEBUG', True):
                # Should raise validation error in production with DEBUG=True
                with pytest.raises(ValueError):
                    settings._validate_production_config()
    
    def test_cors_validation(self):
        """Test CORS configuration validation"""
        # Test production CORS validation
        with patch.object(settings, 'ENVIRONMENT', 'production'):
            localhost_origins = ["http://localhost:3000", "https://app.example.com"]
            with pytest.raises(ValueError):
                settings._validate_cors_origins(localhost_origins, {'ENVIRONMENT': 'production'})
    
    def test_rate_limit_configuration(self):
        """Test rate limit configuration"""
        assert settings.RATE_LIMIT_REQUESTS > 0
        assert settings.RATE_LIMIT_WINDOW > 0
        
        # Test external API rate limits
        middleware = ExternalAPIRateLimitMiddleware(app=Mock())
        limits = middleware.service_limits
        
        assert 'openai' in limits
        assert 'supabase' in limits
        assert 'webhook' in limits
        assert limits['openai']['limit'] > 0
        assert limits['openai']['window'] > 0


class TestErrorHandling:
    """Test error handling and security edge cases"""
    
    def test_invalid_secret_format(self):
        """Test handling of invalid secret formats"""
        manager = SecureSecretsManager()
        
        # Test with None
        result = manager.get_secret(None)
        assert result is None
        
        # Test with empty string
        result = manager.get_secret("")
        assert result is None
    
    def test_webhook_malformed_requests(self):
        """Test webhook handling of malformed requests"""
        validator = WebhookValidator()
        
        # Test missing signature
        with patch.object(validator, '_get_webhook_secret', return_value='secret'):
            assert not validator.validate_signature(b'test', '', 'source')
        
        # Test malformed signature
        with patch.object(validator, '_get_webhook_secret', return_value='secret'):
            assert not validator.validate_signature(b'test', 'malformed', 'source')
    
    def test_circuit_breaker_edge_cases(self):
        """Test circuit breaker edge cases"""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.1)
        
        def intermittent_function(should_fail=True):
            if should_fail:
                raise httpx.HTTPError("Intermittent failure")
            return "success"
        
        # Trigger circuit breaker
        with pytest.raises(httpx.HTTPError):
            cb.call(intermittent_function, should_fail=True)
        
        # Should be open
        with pytest.raises(CircuitBreakerOpen):
            cb.call(intermittent_function, should_fail=False)
        
        # Wait for recovery
        time.sleep(0.2)
        
        # Should recover
        result = cb.call(intermittent_function, should_fail=False)
        assert result == "success"


# Run tests with proper async support
if __name__ == "__main__":
    pytest.main([__file__, "-v"])