"""
Tests para app/services/report_service.py
"""
import pytest
from unittest.mock import patch, MagicMock, AsyncMock, mock_open
import uuid
import json

class TestReportService:
    @pytest.fixture
    def mock_dependencies(self):
        with patch('app.services.report_service.AsyncOpenAI') as mock_openai, \
             patch('app.services.report_service.os.makedirs'):
            mock_openai.return_value = MagicMock()
            yield mock_openai
    
    def test_report_service_initialization(self, mock_dependencies):
        """Inicialización"""
        from app.services.report_service import ReportService
        service = ReportService()
        assert service is not None
        assert service.openai_client is not None
    
    @pytest.mark.asyncio
    async def test_generate_report(self, mock_dependencies):
        """Generación de reporte"""
        with patch('app.services.report_service.process_report_query') as mock_process:
            mock_result = MagicMock()
            mock_result.file_path = "/path/to/report.docx"
            mock_result.message = "Report generated"
            mock_process.return_value = mock_result
            
            from app.services.report_service import ReportService
            service = ReportService()
            service._save_report_info = AsyncMock()
            service._generate_html_preview = AsyncMock(return_value="<html></html>")
            report_id = uuid.uuid4()
            await service.generate_report("Test query", report_id)
            mock_process.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_get_report_info(self, mock_dependencies):
        """Lectura de info de reporte"""
        report_id = uuid.uuid4()
        report_data = {
            "report_id": str(report_id),
            "query": "Test query",
            "status": "ready",
            "timestamp": "2024-01-01T00:00:00"
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(report_data))), \
             patch('os.path.exists', return_value=True):
            from app.services.report_service import ReportService
            service = ReportService()
            result = await service.get_report_info(report_id)
            assert result is not None
            assert str(result.report_id) == str(report_id)
