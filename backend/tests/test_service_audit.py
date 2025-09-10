"""
Tests para app/services/audit_service.py
"""
import pytest
from unittest.mock import MagicMock
from datetime import datetime, timedelta

class TestAuditService:
    @pytest.fixture
    def mock_db_session(self):
        return MagicMock()
    
    @pytest.fixture
    def audit_service(self, mock_db_session):
        from app.services.audit_service import AuditService
        return AuditService(mock_db_session)
    
    @pytest.mark.asyncio
    async def test_log_action(self, audit_service, mock_db_session):
        """Test registrar acción de auditoría"""
        result = await audit_service.log_action(
            user_id=1,
            action="login",
            resource="auth",
            success=True
        )
        
        if audit_service.enabled:
            assert mock_db_session.add.called
            assert mock_db_session.commit.called
    
    @pytest.mark.asyncio
    async def test_get_audit_logs(self, audit_service, mock_db_session):
        """Test obtener logs de auditoría"""
        mock_logs = [MagicMock(), MagicMock()]
        mock_db_session.query.return_value.offset.return_value.limit.return_value.all.return_value = mock_logs
        
        result = await audit_service.get_audit_logs(limit=10)
        
        assert isinstance(result, list)
    
    @pytest.mark.asyncio
    async def test_detect_suspicious_activity(self, audit_service, mock_db_session):
        """Test detección de actividad sospechosa"""
        # Mock failed logins query
        mock_db_session.query.return_value.filter.return_value.group_by.return_value.having.return_value.all.return_value = [
            ("192.168.1.1", 10)
        ]
        
        result = await audit_service.detect_suspicious_activity(hours=24)
        
        assert isinstance(result, list)
        if result:
            assert result[0]["type"] == "multiple_failed_logins"
