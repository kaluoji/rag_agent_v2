"""
Tests para app/services/agent_service.py
"""
import pytest
from unittest.mock import patch, MagicMock

class TestAgentService:
    @pytest.fixture
    def mock_dependencies(self):
        # Global patches are already active, just mock specific services for this test
        with patch('app.services.agent_service.create_client') as mock_supabase, \
             patch('app.services.agent_service.AsyncOpenAI') as mock_openai:
            
            mock_supabase.return_value = MagicMock()
            mock_openai.return_value = MagicMock()
            
            yield {'supabase': mock_supabase, 'openai': mock_openai}
    
    def test_agent_service_initialization(self, mock_dependencies):
        """Inicialización"""
        from app.services.agent_service import AgentService
        service = AgentService()
        assert service is not None
        assert service.supabase is not None
        assert service.openai_client is not None
    
    @pytest.mark.asyncio
    async def test_process_query(self, mock_dependencies):
        """Procesamiento de query"""
        with patch('app.services.agent_service.process_orchestrator_query') as mock_orchestrator:
            mock_result = MagicMock()
            mock_result.response = "Test response"
            mock_result.agent_used = "test_agent"
            mock_result.query_info = None
            mock_result.additional_info = None
            mock_orchestrator.return_value = mock_result
            
            from app.services.agent_service import AgentService
            service = AgentService()
            response, metadata = await service.process_query("Test query")
            assert response == "Test response"
            assert metadata["agent_used"] == "test_agent"
    
    def test_get_agent_service_singleton(self, mock_dependencies):
        """Singleton"""
        from app.services.agent_service import get_agent_service
        s1 = get_agent_service()
        s2 = get_agent_service()
        assert s1 is s2
