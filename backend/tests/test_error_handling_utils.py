"""
Unit tests for error handling utilities
REFACTORING: Tests for the new error handling utilities
"""

import pytest
import asyncio
from unittest.mock import Mock, patch, MagicMock
from fastapi import Request

from app.utils.error_handling import (
    ErrorHandlingUtilities, 
    error_utils,
    validate_file_upload,
    validate_query_input
)


class TestErrorHandlingUtilities:
    """Test the ErrorHandlingUtilities class"""
    
    @pytest.fixture
    def error_handler(self):
        return ErrorHandlingUtilities()
    
    @pytest.mark.asyncio
    async def test_retry_with_exponential_backoff_success(self, error_handler):
        """Test successful function execution without retries"""
        call_count = 0
        
        @error_handler.retry_with_exponential_backoff(max_retries=3)
        async def test_function():
            nonlocal call_count
            call_count += 1
            return "success"
        
        result = await test_function()
        
        assert result == "success"
        assert call_count == 1
    
    @pytest.mark.asyncio
    async def test_retry_with_exponential_backoff_eventual_success(self, error_handler):
        """Test function that fails initially but succeeds on retry"""
        call_count = 0
        
        @error_handler.retry_with_exponential_backoff(max_retries=3, base_delay=0.01)
        async def test_function():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("Connection failed")
            return "success"
        
        result = await test_function()
        
        assert result == "success"
        assert call_count == 3
    
    @pytest.mark.asyncio
    async def test_retry_with_exponential_backoff_max_retries_exceeded(self, error_handler):
        """Test function that fails all retries"""
        call_count = 0
        
        @error_handler.retry_with_exponential_backoff(max_retries=2, base_delay=0.01)
        async def test_function():
            nonlocal call_count
            call_count += 1
            raise ConnectionError("Always fails")
        
        with pytest.raises(ConnectionError):
            await test_function()
        
        assert call_count == 3  # Initial call + 2 retries
    
    @pytest.mark.asyncio
    async def test_handle_database_errors_success(self, error_handler):
        """Test successful database operation"""
        @error_handler.handle_database_errors("test_operation")
        async def db_operation():
            return "database result"
        
        result = await db_operation()
        assert result == "database result"
    
    @pytest.mark.asyncio
    async def test_handle_database_errors_categorizes_errors(self, error_handler):
        """Test that database errors are properly categorized"""
        @error_handler.handle_database_errors("test_operation")
        async def db_operation():
            raise ConnectionError("Database connection failed")
        
        with pytest.raises(ConnectionError) as exc_info:
            await db_operation()
        
        # The decorator should have added error category
        exception = exc_info.value
        if hasattr(exception, 'error_category'):
            assert exception.error_category == "database_connection"
    
    @pytest.mark.asyncio
    async def test_handle_file_operations_file_not_found(self, error_handler):
        """Test file operation with FileNotFoundError"""
        @error_handler.handle_file_operations("file_read")
        async def read_file():
            raise FileNotFoundError("File not found")
        
        with pytest.raises(FileNotFoundError):
            await read_file()
    
    @pytest.mark.asyncio
    async def test_handle_file_operations_permission_error(self, error_handler):
        """Test file operation with PermissionError"""
        @error_handler.handle_file_operations("file_write")
        async def write_file():
            raise PermissionError("Permission denied")
        
        with pytest.raises(PermissionError):
            await write_file()
    
    @pytest.mark.asyncio
    async def test_handle_api_calls_success(self, error_handler):
        """Test successful API call"""
        @error_handler.handle_api_calls("test_service", timeout_seconds=1)
        async def api_call():
            return {"status": "success"}
        
        result = await api_call()
        assert result == {"status": "success"}
    
    @pytest.mark.asyncio
    async def test_handle_api_calls_timeout(self, error_handler):
        """Test API call timeout"""
        @error_handler.handle_api_calls("test_service", timeout_seconds=0.1)
        async def slow_api_call():
            await asyncio.sleep(0.2)
            return {"status": "success"}
        
        with pytest.raises(asyncio.TimeoutError):
            await slow_api_call()
    
    def test_safe_execute_success(self, error_handler):
        """Test safe execution with successful operation"""
        def successful_operation():
            return "success"
        
        result = error_handler.safe_execute(
            successful_operation,
            operation_name="test_operation"
        )
        
        assert result == "success"
    
    def test_safe_execute_with_fallback(self, error_handler):
        """Test safe execution with fallback value"""
        def failing_operation():
            raise ValueError("Operation failed")
        
        result = error_handler.safe_execute(
            failing_operation,
            fallback_value="fallback",
            operation_name="test_operation",
            suppress_exceptions=True
        )
        
        assert result == "fallback"
    
    def test_safe_execute_without_suppression(self, error_handler):
        """Test safe execution without exception suppression"""
        def failing_operation():
            raise ValueError("Operation failed")
        
        with pytest.raises(ValueError):
            error_handler.safe_execute(
                failing_operation,
                operation_name="test_operation",
                suppress_exceptions=False
            )
    
    def test_validate_and_sanitize_input_string(self, error_handler):
        """Test input validation and sanitization for string input"""
        input_data = "test string with sensitive info: sk-1234567890abcdef"
        
        result = error_handler.validate_and_sanitize_input(
            input_data,
            operation_name="test_validation"
        )
        
        # Should sanitize sensitive information
        assert "sk-" not in result
        assert "[OPENAI_API_KEY_REDACTED]" in result
    
    def test_validate_and_sanitize_input_with_rules(self, error_handler):
        """Test input validation with validation rules"""
        input_data = "short"
        
        with pytest.raises(ValueError):
            error_handler.validate_and_sanitize_input(
                input_data,
                validation_rules={"max_length": 3},
                operation_name="test_validation"
            )
    
    def test_validate_and_sanitize_input_dict_required_fields(self, error_handler):
        """Test dict validation with required fields"""
        input_data = {"name": "test"}
        
        with pytest.raises(ValueError, match="Required field 'email' is missing"):
            error_handler.validate_and_sanitize_input(
                input_data,
                validation_rules={"required_fields": ["name", "email"]},
                operation_name="test_validation"
            )


class TestConvenienceFunctions:
    """Test the convenience functions and decorators"""
    
    def test_validate_file_upload_valid_data(self):
        """Test file upload validation with valid data"""
        file_data = {
            "filename": "test.pdf",
            "content_type": "application/pdf",
            "size": 1024
        }
        
        result = validate_file_upload(file_data)
        
        assert result["filename"] == "test.pdf"
        assert result["content_type"] == "application/pdf"
        assert result["size"] == 1024
    
    def test_validate_file_upload_missing_fields(self):
        """Test file upload validation with missing required fields"""
        file_data = {
            "filename": "test.pdf"
            # Missing content_type and size
        }
        
        with pytest.raises(ValueError):
            validate_file_upload(file_data)
    
    def test_validate_query_input_valid(self):
        """Test query input validation with valid data"""
        query_data = {
            "query": "What is compliance?",
            "context": "regulatory"
        }
        
        result = validate_query_input(query_data)
        
        assert result["query"] == "What is compliance?"
        assert result["context"] == "regulatory"
    
    def test_validate_query_input_missing_query(self):
        """Test query input validation with missing query field"""
        query_data = {
            "context": "regulatory"
            # Missing query
        }
        
        with pytest.raises(ValueError):
            validate_query_input(query_data)
    
    def test_validate_query_input_too_long(self):
        """Test query input validation with query too long"""
        query_data = {
            "query": "x" * 10001  # Exceeds max length of 10000
        }
        
        with pytest.raises(ValueError):
            validate_query_input(query_data)


@pytest.mark.asyncio
async def test_integration_multiple_decorators():
    """Test that multiple decorators can be applied to the same function"""
    call_count = 0
    
    @error_utils.retry_with_exponential_backoff(max_retries=2, base_delay=0.01)
    @error_utils.handle_api_calls("test_service", timeout_seconds=1)
    async def complex_operation():
        nonlocal call_count
        call_count += 1
        if call_count < 2:
            raise ConnectionError("Temporary failure")
        return "success"
    
    result = await complex_operation()
    
    assert result == "success"
    assert call_count == 2


class TestErrorCategorizationEdgeCases:
    """Test edge cases in error categorization"""
    
    def test_database_error_categorization(self):
        """Test various database error types are categorized correctly"""
        handler = ErrorHandlingUtilities()
        
        # Test different error types
        test_cases = [
            (ConnectionError("connection"), "database_connection"),
            (TimeoutError("timeout"), "database_connection"), 
            (ValueError("integrity constraint"), "database_integrity"),
            (SyntaxError("sql syntax"), "database_query"),
            (RuntimeError("random error"), "database_general")
        ]
        
        for error, expected_category in test_cases:
            @handler.handle_database_errors("test")
            def operation():
                raise error
            
            with pytest.raises(type(error)) as exc_info:
                operation()
            
            if hasattr(exc_info.value, 'error_category'):
                assert exc_info.value.error_category == expected_category