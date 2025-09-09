"""
Tests avanzados para DocumentService
"""
import pytest
from unittest.mock import patch, MagicMock, AsyncMock, mock_open
from fastapi import HTTPException
import json
import uuid
from datetime import datetime, timedelta

class TestDocumentServiceAdvanced:
    @pytest.fixture
    def document_service(self):
        with patch('os.makedirs'):
            from app.services.document_service import DocumentService
            return DocumentService()
    
    @pytest.mark.asyncio
    async def test_validate_file_security(self, document_service):
        """Test validación de seguridad de archivos"""
        mock_file = MagicMock()
        mock_file.filename = "test.exe"  # Extensión no permitida
        
        with pytest.raises(HTTPException):
            await document_service._validate_file_security(mock_file)
    
    @pytest.mark.asyncio
    async def test_get_document_by_id_expired(self, document_service):
        """Test obtener documento expirado"""
        doc_id = str(uuid.uuid4())
        expired_data = {
            "document_id": doc_id,
            "expires_at": (datetime.now() - timedelta(hours=1)).isoformat()
        }
        
        with patch('builtins.open', mock_open(read_data=json.dumps(expired_data))):
            with patch('os.path.exists', return_value=True):
                document_service._cleanup_expired_document = AsyncMock()
                
                result = await document_service.get_document_by_id(doc_id)
                assert result is None
                document_service._cleanup_expired_document.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_extract_text_from_pdf(self, document_service):
        """Test extracción de texto de PDF"""
        mock_file = MagicMock()
        mock_file.filename = "test.pdf"
        mock_file.content_type = "application/pdf"
        
        with patch('app.services.document_service.extract_text_from_pdf') as mock_extract:
            mock_extract.return_value = "Extracted PDF text"
            
            result = await document_service._extract_text_from_file(mock_file)
            assert result == "Extracted PDF text"
