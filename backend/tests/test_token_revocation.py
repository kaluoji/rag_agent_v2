import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock
import jwt
import secrets

from app.auth.jwt_handler import JWTHandler
from app.auth.token_blacklist_service import TokenBlacklistService
from app.auth.models import User, UserRole
from app.core.config import settings


class TestTokenRevocation:
    """Test suite para la funcionalidad de revocación de tokens."""
    
    def setup_method(self):
        """Configurar cada test."""
        self.jwt_handler = JWTHandler()
        self.mock_user = User(
            id=1,
            username="testuser",
            email="test@example.com",
            hashed_password="hashedpassword",
            role=UserRole.ANALYST,
            is_active=True
        )
    
    def test_access_token_contains_jti(self):
        """Verificar que los access tokens contienen campo jti."""
        token_data = {
            "sub": "1",
            "username": "testuser",
            "email": "test@example.com"
        }
        
        access_token = self.jwt_handler.create_access_token(token_data)
        
        # Decodificar token para verificar contenido
        payload = jwt.decode(access_token, self.jwt_handler.secret_key, algorithms=[self.jwt_handler.algorithm])
        
        assert "jti" in payload
        assert payload["jti"] is not None
        assert len(payload["jti"]) > 0
        assert payload["type"] == "access"
    
    def test_refresh_token_contains_jti(self):
        """Verificar que los refresh tokens contienen campo jti."""
        session_id = "test_session_123"
        refresh_token = self.jwt_handler.create_refresh_token(1, session_id)
        
        # Decodificar token para verificar contenido
        payload = jwt.decode(refresh_token, self.jwt_handler.secret_key, algorithms=[self.jwt_handler.algorithm])
        
        assert "jti" in payload
        assert payload["jti"] is not None
        assert len(payload["jti"]) > 0
        assert payload["type"] == "refresh"
    
    @patch('app.auth.jwt_handler.token_blacklist_service')
    def test_revoke_token_success(self, mock_blacklist_service):
        """Test de revocación exitosa de token."""
        # Configurar mock
        mock_blacklist_service.blacklist_token.return_value = True
        
        # Crear token
        token_data = {"sub": "1", "username": "testuser"}
        token = self.jwt_handler.create_access_token(token_data)
        
        # Revocar token
        result = self.jwt_handler.revoke_token(token, "test_revocation")
        
        # Verificar resultado
        assert result is True
        mock_blacklist_service.blacklist_token.assert_called_once()
        
        # Verificar argumentos de la llamada
        args, kwargs = mock_blacklist_service.blacklist_token.call_args
        assert len(args) == 3  # jti, expires_at, reason
        assert args[2] == "test_revocation"  # reason
    
    @patch('app.auth.jwt_handler.token_blacklist_service')
    def test_revoke_token_without_jti(self, mock_blacklist_service):
        """Test de revocación de token sin jti."""
        # Crear token manualmente sin jti
        payload = {
            "sub": "1",
            "username": "testuser",
            "exp": datetime.utcnow() + timedelta(minutes=30),
            "iat": datetime.utcnow(),
            "type": "access"
            # No incluir jti
        }
        
        token = jwt.encode(payload, self.jwt_handler.secret_key, algorithm=self.jwt_handler.algorithm)
        
        # Intentar revocar token
        result = self.jwt_handler.revoke_token(token)
        
        # Verificar que falla
        assert result is False
        mock_blacklist_service.blacklist_token.assert_not_called()
    
    @patch('app.auth.jwt_handler.token_blacklist_service')
    def test_revoke_expired_token(self, mock_blacklist_service):
        """Test de revocación de token ya expirado."""
        # Crear token ya expirado - usar timestamp para mayor precisión
        expired_time = datetime.utcnow() - timedelta(minutes=30)
        payload = {
            "sub": "1",
            "username": "testuser",
            "exp": int(expired_time.timestamp()),  # Convertir a timestamp
            "iat": int((datetime.utcnow() - timedelta(minutes=60)).timestamp()),
            "type": "access",
            "jti": secrets.token_urlsafe(32)
        }
        
        token = jwt.encode(payload, self.jwt_handler.secret_key, algorithm=self.jwt_handler.algorithm)
        
        # Intentar revocar token
        result = self.jwt_handler.revoke_token(token)
        
        # Verificar que retorna True pero no llama al blacklist
        assert result is True
        mock_blacklist_service.blacklist_token.assert_not_called()
    
    @patch('app.auth.jwt_handler.token_blacklist_service')
    def test_revoke_multiple_tokens(self, mock_blacklist_service):
        """Test de revocación múltiple de tokens."""
        # Configurar mock
        mock_blacklist_service.blacklist_multiple_tokens.return_value = 2
        
        # Crear múltiples tokens
        tokens = []
        for i in range(3):
            token_data = {"sub": str(i), "username": f"user{i}"}
            token = self.jwt_handler.create_access_token(token_data)
            tokens.append(token)
        
        # Revocar múltiples tokens
        result = self.jwt_handler.revoke_multiple_tokens(tokens, "bulk_test")
        
        # Verificar resultado
        assert result["success"] == 2
        assert result["failed"] == 1
        assert isinstance(result["errors"], list)
        mock_blacklist_service.blacklist_multiple_tokens.assert_called_once()
    
    @patch('app.auth.jwt_handler.token_blacklist_service')
    def test_is_token_revoked_true(self, mock_blacklist_service):
        """Test de verificación de token revocado."""
        # Configurar mock
        mock_blacklist_service.is_token_blacklisted.return_value = True
        
        # Crear token
        token_data = {"sub": "1", "username": "testuser"}
        token = self.jwt_handler.create_access_token(token_data)
        
        # Verificar revocación
        result = self.jwt_handler.is_token_revoked(token)
        
        # Verificar resultado
        assert result is True
        mock_blacklist_service.is_token_blacklisted.assert_called_once()
    
    @patch('app.auth.jwt_handler.token_blacklist_service')
    def test_is_token_revoked_false(self, mock_blacklist_service):
        """Test de verificación de token no revocado."""
        # Configurar mock
        mock_blacklist_service.is_token_blacklisted.return_value = False
        
        # Crear token
        token_data = {"sub": "1", "username": "testuser"}
        token = self.jwt_handler.create_access_token(token_data)
        
        # Verificar revocación
        result = self.jwt_handler.is_token_revoked(token)
        
        # Verificar resultado
        assert result is False
        mock_blacklist_service.is_token_blacklisted.assert_called_once()
    
    def test_is_token_revoked_invalid_token(self):
        """Test de verificación de token inválido."""
        invalid_token = "invalid.token.here"
        
        # Verificar revocación
        result = self.jwt_handler.is_token_revoked(invalid_token)
        
        # Token inválido se considera revocado
        assert result is True
    
    @patch('app.auth.jwt_handler.token_blacklist_service')
    def test_is_token_revoked_no_jti(self, mock_blacklist_service):
        """Test de verificación de token sin jti."""
        # Crear token sin jti
        payload = {
            "sub": "1",
            "username": "testuser",
            "exp": datetime.utcnow() + timedelta(minutes=30),
            "iat": datetime.utcnow(),
            "type": "access"
            # No incluir jti
        }
        
        token = jwt.encode(payload, self.jwt_handler.secret_key, algorithm=self.jwt_handler.algorithm)
        
        # Verificar revocación
        result = self.jwt_handler.is_token_revoked(token)
        
        # Sin jti, no se puede verificar revocación
        assert result is False
        mock_blacklist_service.is_token_blacklisted.assert_not_called()


class TestTokenBlacklistService:
    """Test suite para TokenBlacklistService."""
    
    def setup_method(self):
        """Configurar cada test."""
        self.service = TokenBlacklistService()
        # Mock Redis client
        self.service.redis_client = Mock()
    
    def test_blacklist_token_success(self):
        """Test de agregar token a blacklist exitosamente."""
        # Configurar mock
        self.service.redis_client.hset.return_value = True
        self.service.redis_client.expire.return_value = True
        
        # Datos del token
        jti = "test_jti_123"
        expires_at = datetime.utcnow() + timedelta(minutes=30)
        reason = "test_reason"
        
        # Blacklist token
        result = self.service.blacklist_token(jti, expires_at, reason)
        
        # Verificar resultado
        assert result is True
        self.service.redis_client.hset.assert_called_once()
        self.service.redis_client.expire.assert_called_once()
    
    def test_blacklist_token_no_redis(self):
        """Test de agregar token sin Redis disponible."""
        # Simular Redis no disponible
        self.service.redis_client = None
        
        # Datos del token
        jti = "test_jti_123"
        expires_at = datetime.utcnow() + timedelta(minutes=30)
        reason = "test_reason"
        
        # Blacklist token
        result = self.service.blacklist_token(jti, expires_at, reason)
        
        # Verificar que falla
        assert result is False
    
    def test_is_token_blacklisted_true(self):
        """Test de verificación de token blacklisteado."""
        # Configurar mock
        self.service.redis_client.get.return_value = "revoked"
        
        # Verificar blacklist
        result = self.service.is_token_blacklisted("test_jti")
        
        # Verificar resultado
        assert result is True
        self.service.redis_client.get.assert_called_once_with("blacklist:test_jti")
    
    def test_is_token_blacklisted_false(self):
        """Test de verificación de token no blacklisteado."""
        # Configurar mock
        self.service.redis_client.get.return_value = None
        
        # Verificar blacklist
        result = self.service.is_token_blacklisted("test_jti")
        
        # Verificar resultado
        assert result is False
        self.service.redis_client.get.assert_called_once_with("blacklist:test_jti")
    
    def test_is_token_blacklisted_no_redis(self):
        """Test de verificación sin Redis disponible."""
        # Simular Redis no disponible
        self.service.redis_client = None
        
        # Verificar blacklist
        result = self.service.is_token_blacklisted("test_jti")
        
        # Sin Redis, asume no blacklisteado
        assert result is False
    
    def test_blacklist_multiple_tokens(self):
        """Test de blacklist múltiple."""
        # Configurar mock pipeline
        mock_pipe = Mock()
        self.service.redis_client.pipeline.return_value = mock_pipe
        mock_pipe.execute.return_value = [True, True, True, True]  # 2 tokens * 2 operations
        
        # Datos de tokens
        token_list = [
            ("jti1", datetime.utcnow() + timedelta(minutes=30), "reason1"),
            ("jti2", datetime.utcnow() + timedelta(minutes=30), "reason2")
        ]
        
        # Blacklist múltiple
        result = self.service.blacklist_multiple_tokens(token_list)
        
        # Verificar resultado
        assert result == 2
        mock_pipe.execute.assert_called_once()
    
    def test_health_check_healthy(self):
        """Test de health check exitoso."""
        # Configurar mock
        self.service.redis_client.ping.return_value = True
        
        # Health check
        result = self.service.health_check()
        
        # Verificar resultado
        assert result["status"] == "healthy"
        assert result["redis_connected"] is True
        self.service.redis_client.ping.assert_called_once()
    
    def test_health_check_unhealthy(self):
        """Test de health check fallido."""
        # Simular Redis no disponible
        self.service.redis_client = None
        
        # Health check
        result = self.service.health_check()
        
        # Verificar resultado
        assert result["status"] == "unhealthy"
        assert result["redis_connected"] is False
        assert "error" in result


if __name__ == "__main__":
    pytest.main([__file__])