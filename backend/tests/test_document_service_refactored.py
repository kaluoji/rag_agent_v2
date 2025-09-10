"""
Unit tests for the refactored DocumentService
REFACTORING: Tests for improved error handling and secure logging
"""

import pytest
import os
import json
import tempfile
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from datetime import datetime, timedelta
from fastapi import UploadFile, HTTPException, Request

from app.services.document_service import DocumentService, DocumentProcessingResult
from app.models.schemas import DocumentMetadata


class TestDocumentServiceRefactored:
    """Test the refactored DocumentService with improved error handling"""
    
    @pytest.fixture
    def mock_settings(self):
        """Mock settings for testing"""
        with patch('app.services.document_service.settings') as mock:
            mock.REPORTS_DIR = tempfile.mkdtemp()
            yield mock
    
    @pytest.fixture
    def document_service(self, mock_settings):
        """Create DocumentService instance for testing"""
        return DocumentService()
    
    @pytest.fixture
    def mock_upload_file(self):
        """Create a mock UploadFile for testing"""
        mock_file = Mock(spec=UploadFile)
        mock_file.filename = "test.pdf"
        mock_file.content_type = "application/pdf"
        mock_file.size = 1024
        mock_file.read = AsyncMock(return_value=b"test content")
        mock_file.seek = AsyncMock()
        return mock_file
    
    @pytest.fixture
    def mock_request(self):
        """Create a mock Request for testing"""
        request = Mock(spec=Request)
        request.method = "POST"
        request.url.path = "/test"
        request.query_params = {}
        request.headers = {"user-agent": "test-agent"}
        request.client.host = "127.0.0.1"
        return request
    
    @pytest.mark.asyncio
    async def test_upload_and_process_documents_success(
        self, 
        document_service, 
        mock_upload_file,
        mock_request
    ):
        """Test successful document upload and processing"""
        with patch.object(document_service, '_validate_file_security') as mock_validate:
            with patch.object(document_service, '_process_single_document') as mock_process:
                mock_metadata = DocumentMetadata(
                    document_id="test-id",
                    original_filename="test.pdf",
                    content_type="application/pdf",
                    file_size=1024,
                    extracted_text_length=100,
                    upload_timestamp=datetime.now(),
                    processing_status="completed",
                    expires_at=datetime.now() + timedelta(hours=24)
                )
                mock_process.return_value = mock_metadata
                
                result = await document_service.upload_and_process_documents(
                    files=[mock_upload_file],
                    request=mock_request
                )
                
                assert len(result) == 1
                assert result[0] == mock_metadata
                mock_validate.assert_called_once()
                mock_process.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_upload_and_process_documents_validation_error(
        self, 
        document_service, 
        mock_upload_file,
        mock_request
    ):
        """Test document upload with validation error"""
        with patch.object(document_service, '_validate_file_security') as mock_validate:
            mock_validate.side_effect = HTTPException(
                status_code=400, 
                detail="Invalid file type"
            )
            
            with pytest.raises(HTTPException) as exc_info:
                await document_service.upload_and_process_documents(
                    files=[mock_upload_file],
                    request=mock_request
                )
            
            assert exc_info.value.status_code == 400
    
    @pytest.mark.asyncio
    async def test_upload_and_process_documents_processing_error_with_request(
        self, 
        document_service, 
        mock_upload_file,
        mock_request
    ):
        """Test document processing error with request context"""
        with patch.object(document_service, '_validate_file_security'):
            with patch.object(document_service, '_process_single_document') as mock_process:
                mock_process.side_effect = Exception("Processing failed")
                
                with patch('app.services.document_service.secure_error_handler') as mock_handler:
                    mock_handler.log_error_securely.return_value = "req_123"
                    mock_handler.create_error_response.return_value = (
                        {"message": "Error procesando documento"}, 400
                    )
                    
                    with pytest.raises(HTTPException) as exc_info:
                        await document_service.upload_and_process_documents(
                            files=[mock_upload_file],
                            request=mock_request
                        )
                    
                    assert exc_info.value.status_code == 400
                    mock_handler.log_error_securely.assert_called_once()
                    mock_handler.create_error_response.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_upload_and_process_documents_processing_error_without_request(
        self, 
        document_service, 
        mock_upload_file
    ):
        """Test document processing error without request context"""
        with patch.object(document_service, '_validate_file_security'):
            with patch.object(document_service, '_process_single_document') as mock_process:
                mock_process.side_effect = Exception("Processing failed")
                
                with patch('app.services.document_service.secure_log_error') as mock_log:
                    with pytest.raises(HTTPException) as exc_info:
                        await document_service.upload_and_process_documents(
                            files=[mock_upload_file],
                            request=None
                        )
                    
                    assert exc_info.value.status_code == 400
                    mock_log.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_get_document_by_id_success(self, document_service):
        """Test successful document retrieval by ID"""
        document_id = "test-id"
        
        # Create temporary metadata file
        metadata_dir = os.path.join(document_service.metadata_storage)
        os.makedirs(metadata_dir, exist_ok=True)
        metadata_path = os.path.join(metadata_dir, f"{document_id}.json")
        
        test_metadata = {
            "document_id": document_id,
            "original_filename": "test.pdf",
            "content_type": "application/pdf",
            "file_size": 1024,
            "extracted_text_length": 100,
            "upload_timestamp": datetime.now().isoformat(),
            "processing_status": "completed",
            "expires_at": (datetime.now() + timedelta(hours=24)).isoformat()
        }
        
        with open(metadata_path, "w") as f:
            json.dump(test_metadata, f)
        
        try:
            result = await document_service.get_document_by_id(document_id)
            
            assert result is not None
            assert result.document_id == document_id
            assert result.original_filename == "test.pdf"
        finally:
            # Cleanup
            if os.path.exists(metadata_path):
                os.remove(metadata_path)
    
    @pytest.mark.asyncio
    async def test_get_document_by_id_not_found(self, document_service):
        """Test document retrieval for non-existent document"""
        result = await document_service.get_document_by_id("non-existent-id")
        assert result is None
    
    @pytest.mark.asyncio
    async def test_get_document_by_id_expired(self, document_service):
        """Test document retrieval for expired document"""
        document_id = "expired-id"
        
        # Create temporary metadata file with expired date
        metadata_dir = os.path.join(document_service.metadata_storage)
        os.makedirs(metadata_dir, exist_ok=True)
        metadata_path = os.path.join(metadata_dir, f"{document_id}.json")
        
        test_metadata = {
            "document_id": document_id,
            "original_filename": "test.pdf",
            "content_type": "application/pdf",
            "file_size": 1024,
            "extracted_text_length": 100,
            "upload_timestamp": datetime.now().isoformat(),
            "processing_status": "completed",
            "expires_at": (datetime.now() - timedelta(hours=1)).isoformat()  # Expired
        }
        
        with open(metadata_path, "w") as f:
            json.dump(test_metadata, f)
        
        with patch.object(document_service, '_cleanup_expired_document') as mock_cleanup:
            result = await document_service.get_document_by_id(document_id)
            
            assert result is None
            mock_cleanup.assert_called_once_with(document_id)
    
    @pytest.mark.asyncio
    async def test_get_document_by_id_json_error(self, document_service):
        """Test document retrieval with corrupted JSON"""
        document_id = "corrupted-id"
        
        # Create corrupted metadata file
        metadata_dir = os.path.join(document_service.metadata_storage)
        os.makedirs(metadata_dir, exist_ok=True)
        metadata_path = os.path.join(metadata_dir, f"{document_id}.json")
        
        with open(metadata_path, "w") as f:
            f.write("invalid json content")
        
        try:
            with patch('app.services.document_service.secure_log_error') as mock_log:
                result = await document_service.get_document_by_id(document_id)
                
                assert result is None
                mock_log.assert_called_once()
        finally:
            # Cleanup
            if os.path.exists(metadata_path):
                os.remove(metadata_path)
    
    @pytest.mark.asyncio
    async def test_extract_text_from_file_pdf_success(self, document_service, mock_upload_file):
        """Test PDF text extraction success"""
        mock_upload_file.content_type = "application/pdf"
        
        with patch('app.services.document_service.extract_text_from_pdf') as mock_extract:
            mock_extract.return_value = "Extracted PDF text"
            
            result = await document_service._extract_text_from_file(mock_upload_file)
            
            assert result == "Extracted PDF text"
            mock_extract.assert_called_once_with(mock_upload_file)
    
    @pytest.mark.asyncio
    async def test_extract_text_from_file_text_success(self, document_service, mock_upload_file):
        """Test plain text extraction success"""
        mock_upload_file.content_type = "text/plain"
        mock_upload_file.read.return_value = b"Plain text content"
        
        result = await document_service._extract_text_from_file(mock_upload_file)
        
        assert result == "Plain text content"
    
    @pytest.mark.asyncio
    async def test_extract_text_from_file_error(self, document_service, mock_upload_file):
        """Test text extraction with error"""
        mock_upload_file.content_type = "text/plain"
        mock_upload_file.read.side_effect = Exception("Read error")
        
        with patch('app.services.document_service.secure_log_error') as mock_log:
            result = await document_service._extract_text_from_file(mock_upload_file)
            
            assert "Error: No se pudo extraer texto" in result
            mock_log.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_extract_text_from_pdf_import_error(self, document_service, mock_upload_file):
        """Test PDF extraction with PyPDF2 import error"""
        with patch('app.services.document_service.secure_log_error') as mock_log:
            with patch('builtins.__import__', side_effect=ImportError("PyPDF2 not found")):
                result = await document_service._extract_text_from_pdf(mock_upload_file)
                
                assert "sin procesador PDF disponible" in result
                mock_log.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_extract_text_from_docx_import_error(self, document_service, mock_upload_file):
        """Test DOCX extraction with python-docx import error"""
        with patch('app.services.document_service.secure_log_error') as mock_log:
            with patch('builtins.__import__', side_effect=ImportError("docx not found")):
                result = await document_service._extract_text_from_docx(mock_upload_file)
                
                assert "sin procesador DOCX disponible" in result
                mock_log.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_cleanup_expired_document_success(self, document_service):
        """Test successful cleanup of expired document"""
        document_id = "cleanup-test"
        
        # Create test files
        metadata_dir = document_service.metadata_storage
        document_dir = document_service.document_storage
        os.makedirs(metadata_dir, exist_ok=True)
        os.makedirs(document_dir, exist_ok=True)
        
        metadata_file = os.path.join(metadata_dir, f"{document_id}.json")
        document_file = os.path.join(document_dir, f"{document_id}_test.pdf")
        
        # Create test files
        with open(metadata_file, "w") as f:
            json.dump({"test": "data"}, f)
        with open(document_file, "w") as f:
            f.write("test content")
        
        assert os.path.exists(metadata_file)
        assert os.path.exists(document_file)
        
        with patch('app.services.document_service.secure_log_error') as mock_log:
            await document_service._cleanup_expired_document(document_id)
            
            assert not os.path.exists(metadata_file)
            assert not os.path.exists(document_file)
            assert mock_log.call_count == 2  # One for metadata, one for files
    
    @pytest.mark.asyncio
    async def test_cleanup_expired_document_error(self, document_service):
        """Test cleanup with error"""
        document_id = "error-cleanup"
        
        with patch('os.path.exists', return_value=True):
            with patch('os.remove', side_effect=PermissionError("Permission denied")):
                with patch('app.services.document_service.secure_log_error') as mock_log:
                    await document_service._cleanup_expired_document(document_id)
                    
                    # Should log the error
                    mock_log.assert_called()
                    # Check that error cleanup is logged
                    error_calls = [call for call in mock_log.call_args_list 
                                 if "Error limpiando documento expirado" in call[0][0]]
                    assert len(error_calls) > 0


class TestDocumentServiceIntegration:
    """Integration tests for DocumentService"""
    
    @pytest.mark.asyncio
    async def test_full_document_lifecycle(self, tmp_path):
        """Test the complete document lifecycle"""
        with patch('app.services.document_service.settings') as mock_settings:
            mock_settings.REPORTS_DIR = str(tmp_path)
            
            service = DocumentService()
            
            # Create mock file
            mock_file = Mock(spec=UploadFile)
            mock_file.filename = "lifecycle_test.txt"
            mock_file.content_type = "text/plain"
            mock_file.size = 512
            mock_file.read = AsyncMock(return_value=b"test content for lifecycle")
            mock_file.seek = AsyncMock()
            
            # Upload and process
            results = await service.upload_and_process_documents([mock_file])
            
            assert len(results) == 1
            document_id = results[0].document_id
            
            # Retrieve document
            retrieved = await service.get_document_by_id(document_id)
            
            assert retrieved is not None
            assert retrieved.document_id == document_id
            assert retrieved.original_filename == "lifecycle_test.txt"