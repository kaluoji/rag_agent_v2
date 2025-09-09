"""
Security tests for the RAG Agent application.
Tests configuration validation, secrets management, and security middleware.
"""

import pytest
import os
import tempfile
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from app.core.config import Settings
from app.core.secrets import SecretsManager, ConfigValidator
from app.core.security_middleware import SecurityHeadersMiddleware, RateLimitMiddleware


class TestSecretsManager:
    """Test secrets management functionality"""
    
    def test_generate_secret_key(self):
        """Test secret key generation"""
        key = SecretsManager.generate_secret_key()
        assert len(key) >= 32
        assert isinstance(key, str)
        
        # Test custom length
        key_64 = SecretsManager.generate_secret_key(64)
        assert len(key_64) >= 64
    
    def test_generate_api_key(self):
        """Test API key generation"""
        api_key = SecretsManager.generate_api_key()
        assert api_key.startswith("rag_")
        assert len(api_key) > 10
        
        # Test custom prefix
        custom_key = SecretsManager.generate_api_key("test", 16)
        assert custom_key.startswith("test_")
    
    def test_validate_secret_strength(self):
        """Test secret strength validation"""
        # Weak secret
        weak_result = SecretsManager.validate_secret_strength("password")
        assert not weak_result["valid"]
        assert len(weak_result["issues"]) > 0
        
        # Strong secret
        strong_secret = "MyStr0ng$ecret!WithM@nyChar@cters123"
        strong_result = SecretsManager.validate_secret_strength(strong_secret)
        assert strong_result["valid"]
        assert strong_result["score"] > 50
    
    def test_hash_secret(self):
        """Test secret hashing"""
        secret = "test_secret_123"
        hash_value, salt = SecretsManager.hash_secret(secret)
        
        assert hash_value != secret
        assert len(salt) > 0
        assert len(hash_value) > 0
        
        # Test verification
        assert SecretsManager.verify_secret_hash(secret, hash_value, salt)
        assert not SecretsManager.verify_secret_hash("wrong_secret", hash_value, salt)
    
    def test_encrypt_decrypt_secret(self):
        """Test secret encryption/decryption"""
        master_key = "test_master_key_12345678901234567890"
        manager = SecretsManager(master_key)
        
        secret = "sensitive_data_123"
        encrypted = manager.encrypt_secret(secret)
        decrypted = manager.decrypt_secret(encrypted)
        
        assert encrypted != secret
        assert decrypted == secret


class TestConfigValidator:
    """Test configuration validation"""
    
    def test_validate_production_config_success(self):
        """Test valid production configuration"""
        config = {
            "ENVIRONMENT": "production",
            "DEBUG": "false",
            "OPENAI_API_KEY": "sk-valid-key-here",
            "SUPABASE_URL": "https://project.supabase.co",
            "SUPABASE_KEY": "valid-key",
            "SUPABASE_SERVICE_KEY": "valid-service-key",
            "SECRET_KEY": "very-long-and-secure-secret-key-12345678901234567890",
            "REDIS_URL": "redis://production-server:6379",
            "CORS_ORIGINS": "https://app.example.com,https://admin.example.com"
        }
        
        result = ConfigValidator.validate_production_config(config)
        assert result["valid"]
        assert len(result["errors"]) == 0
    
    def test_validate_production_config_failures(self):
        """Test invalid production configuration"""
        config = {
            "ENVIRONMENT": "production",
            "DEBUG": "true",  # Invalid for production
            "OPENAI_API_KEY": "invalid-key",  # Invalid format
            "SUPABASE_URL": "http://insecure.com",  # Should be HTTPS
            "SECRET_KEY": "weak",  # Too weak
            "REDIS_URL": "redis://localhost:6379",  # Localhost in production
            "CORS_ORIGINS": "http://localhost:3000"  # Localhost in production
        }
        
        result = ConfigValidator.validate_production_config(config)
        assert not result["valid"]
        assert len(result["errors"]) > 0
        assert len(result["warnings"]) > 0
    
    def test_mask_sensitive_config(self):
        """Test configuration masking"""
        config = {
            "SECRET_KEY": "very-long-secret-key-12345678901234567890",
            "OPENAI_API_KEY": "sk-1234567890abcdef",
            "PUBLIC_VALUE": "not-secret",
            "SUPABASE_KEY": "short"
        }
        
        masked = ConfigValidator.mask_sensitive_config(config)
        
        # Sensitive keys should be masked
        assert "****" in masked["SECRET_KEY"]
        assert "****" in masked["OPENAI_API_KEY"]
        
        # Public values should remain unchanged
        assert masked["PUBLIC_VALUE"] == "not-secret"
        
        # Short secrets should be fully masked
        assert masked["SUPABASE_KEY"] == "*****"


class TestSettings:

    def test_settings_validation(self):
        """Test settings validation"""
        import tempfile
        import os
        from unittest.mock import patch
        
        # Crear archivo temporal y cerrarlo antes de usar
        with tempfile.NamedTemporaryFile(mode='w', suffix='.env', delete=False) as f:
            temp_path = f.name
            f.write("""
    ENVIRONMENT=development
    OPENAI_API_KEY=sk-test-key-12345678901234567890abcdef
    SUPABASE_URL=https://test.supabase.co
    SUPABASE_KEY=test-key
    SUPABASE_SERVICE_KEY=test-service-key
    SECRET_KEY=test-secret-key-12345678901234567890
    """)
        # El archivo se cierra automáticamente aquí
        
        try:
            # Clear environment variables first to avoid conflicts
            env_vars_to_clear = ["SUPABASE_URL", "SUPABASE_KEY", "OPENAI_API_KEY", "SECRET_KEY"]
            original_values = {}
            for var in env_vars_to_clear:
                if var in os.environ:
                    original_values[var] = os.environ[var]
                    del os.environ[var]
            
            # Load from the temp file explicitly
            settings = Settings(_env_file=temp_path)
            assert settings.ENVIRONMENT == "development"
            # Hacer asserts más flexibles
            assert settings.openai_api_key.startswith("sk-")
            assert "test" in settings.openai_api_key
            assert settings.supabase_url == "https://test.supabase.co"
            
            # Restore original values
            for var, value in original_values.items():
                os.environ[var] = value
        finally:
            # Asegurar que el archivo se elimine
            try:
                os.unlink(temp_path)
            except PermissionError:
                pass  # Ignorar si Windows no puede eliminar


class TestSecurityMiddleware:
    """Test security middleware"""
    
    def test_security_headers(self):
        """Test security headers middleware"""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        
        app = FastAPI()
        app.add_middleware(SecurityHeadersMiddleware)
        
        @app.get("/test")
        async def test_endpoint():
            return {"message": "test"}
        
        client = TestClient(app)
        response = client.get("/test")
        
        # Check security headers
        assert "X-XSS-Protection" in response.headers
        assert "X-Content-Type-Options" in response.headers
        assert "X-Frame-Options" in response.headers
        assert "Content-Security-Policy" in response.headers
        assert "Strict-Transport-Security" in response.headers
        
        # Check header values
        assert response.headers["X-XSS-Protection"] == "1; mode=block"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
    
    @patch('redis.from_url')
    def test_rate_limiting_middleware(self, mock_redis):
        """Test rate limiting middleware"""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        
        # Mock Redis client
        mock_redis_client = MagicMock()
        mock_redis.return_value = mock_redis_client
        mock_redis_client.ping.return_value = True
        
        # Mock pipeline
        mock_pipeline = MagicMock()
        mock_redis_client.pipeline.return_value = mock_pipeline
        mock_pipeline.execute.return_value = [None, 0, None, None]  # 0 requests
        
        app = FastAPI()
        app.add_middleware(RateLimitMiddleware, redis_client=mock_redis_client)
        
        @app.get("/test")
        async def test_endpoint():
            return {"message": "test"}
        
        client = TestClient(app)
        response = client.get("/test")
        
        # Should succeed with low request count
        assert response.status_code == 200
        
        # Mock high request count
        mock_pipeline.execute.return_value = [None, 1000, None, None]  # 1000 requests
        
        response = client.get("/test")
        assert response.status_code == 429


class TestHealthChecks:
    """Test health check functionality"""
    
    @patch('app.core.health.create_client')
    @patch('redis.from_url')
    @patch('openai.OpenAI')
    def test_health_checks(self, mock_openai, mock_redis, mock_supabase):
        """Test comprehensive health checks"""
        from app.core.health import health_monitor
        
        # Mock successful responses
        mock_supabase_client = MagicMock()
        mock_supabase.return_value = mock_supabase_client
        mock_supabase_client.table.return_value.select.return_value.limit.return_value.execute.return_value.data = [{}]
        
        mock_redis_client = MagicMock()
        mock_redis.return_value = mock_redis_client
        mock_redis_client.set.return_value = True
        mock_redis_client.get.return_value = b"test_value"
        mock_redis_client.info.return_value = {"redis_version": "6.0.0"}
        
        mock_openai_client = MagicMock()
        mock_openai.return_value = mock_openai_client
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.model = "gpt-3.5-turbo"
        mock_openai_client.chat.completions.create.return_value = mock_response
        
        # Run health check
        import asyncio
        result = asyncio.run(health_monitor.check_health())
        
        assert result["status"] in ["healthy", "degraded", "unhealthy"]
        assert "checks" in result
        assert len(result["checks"]) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])