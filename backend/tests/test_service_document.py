"""
Tests para app/services/document_service.py
"""
import pytest
from unittest.mock import patch, MagicMock, AsyncMock, mock_open
from fastapi import UploadFile

class TestDocumentService:
    @pytest.fixture
    def mock_upload_file(self):
        """Mock de UploadFile"""
        file = MagicMock(spec=UploadFile)
        file.filename = "test.pdf"
        file.content_type = "application/pdf"
        file.read = AsyncMock(return_value=b"test content")
        file.seek = AsyncMock()
        return file
    
    def test_document_service_initialization(self):
        """Inicialización"""
        with patch('os.makedirs'):
            from app.services.document_service import DocumentService
            service = DocumentService()
            assert service is not None
    
    @pytest.mark.asyncio
    async def test_upload_and_process_documents(self, mock_upload_file):
        """Subida y procesamiento de documentos"""
        with patch('os.makedirs'), \
             patch('builtins.open', mock_open()), \
             patch('app.services.document_service.DocumentService._validate_file_security') as mock_validate, \
             patch('app.services.document_service.DocumentService._extract_text_from_file') as mock_extract:
            
            mock_validate.return_value = None
            mock_extract.return_value = "Extracted text"
            
            from app.services.document_service import DocumentService
            service = DocumentService()
            service._save_document_metadata = AsyncMock()
            
            result = await service.upload_and_process_documents(
                files=[mock_upload_file],
                user_id="test_user"
            )
            assert len(result) == 1
            assert result[0].original_filename == "test.pdf"
