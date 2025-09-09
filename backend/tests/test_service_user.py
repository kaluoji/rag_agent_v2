"""
Tests para app/services/user_service.py
"""
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timedelta

class TestUserService:
    @pytest.fixture
    def mock_db_session(self):
        """Mock de sesión de base de datos"""
        return MagicMock()
    
    @pytest.fixture
    def user_service(self, mock_db_session):
        """Instancia del servicio con DB mockeada"""
        from app.services.user_service import UserService
        return UserService(mock_db_session)
    
    @pytest.mark.asyncio
    async def test_create_user(self, user_service, mock_db_session):
        """Test crear usuario"""
        from app.auth.models import UserCreate
        
        user_data = UserCreate(
            email="test@example.com",
            username="testuser",
            full_name="Test User",
            password="securepass123",
            role="reader"
        )
        
        # Mock query para verificar que no existe
        mock_db_session.query.return_value.filter.return_value.first.return_value = None
        
        result = await user_service.create_user(user_data)
        
        assert mock_db_session.add.called
        assert mock_db_session.commit.called
    
    @pytest.mark.asyncio
    async def test_authenticate_user(self, user_service, mock_db_session):
        """Test autenticación de usuario"""
        from unittest.mock import AsyncMock
        
        mock_user = MagicMock()
        mock_user.is_active = True
        mock_user.verify_password.return_value = True
        
        # Use AsyncMock for async methods
        user_service.get_user_by_username = AsyncMock(return_value=mock_user)
        user_service.update_last_login = AsyncMock()
        
        result = await user_service.authenticate_user("testuser", "password")
        
        assert result == mock_user
        user_service.update_last_login.assert_called_once_with(mock_user.id)
    
    @pytest.mark.asyncio
    async def test_create_user_session(self, user_service, mock_db_session):
        """Test crear sesión de usuario"""
        expires_at = datetime.utcnow() + timedelta(hours=1)
        
        result = await user_service.create_user_session(
            user_id=1,
            session_token="test_token",
            expires_at=expires_at,
            ip_address="127.0.0.1"
        )
        
        assert mock_db_session.add.called
        assert mock_db_session.commit.called
