"""
Comprehensive test suite for Centralized Error Handling Utilities
Tests retry mechanisms, error categorization, decorators, and validation utilities.
"""

import pytest
import asyncio
import time
from unittest.mock import MagicMock, patch, AsyncMock
from typing import Dict, Any
import tempfile
import os
from pathlib import Path

from app.utils.error_handling import (
    ErrorHandlingUtilities,
    error_utils,
    retry_api_call,
    handle_db_operation,
    handle_file_operation,
    handle_external_api,
    validate_file_upload,
    validate_query_input
)


class TestRetryWithExponentialBackoff:
    """Test suite for retry mechanism with exponential backoff."""
    
    @pytest.fixture
    def mock_function(self):
        """Create a mock function for testing retries."""
        return MagicMock()
    
    def test_successful_operation_no_retries(self, mock_function):
        """Test that successful operations don't trigger retries."""
        mock_function.return_value = "success"
        
        @error_utils.retry_with_exponential_backoff(max_retries=3)
        def test_func():
            return mock_function()
        
        result = asyncio.run(test_func())
        
        assert result == "success"
        assert mock_function.call_count == 1
    
    @pytest.mark.asyncio
    async def test_async_function_retry_mechanism(self):
        """Test retry mechanism with async functions."""
        call_count = 0
        
        @error_utils.retry_with_exponential_backoff(max_retries=2, base_delay=0.1)
        async def failing_async_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError(f"Attempt {call_count} failed")
            return "success"
        
        result = await failing_async_func()
        
        assert result == "success"
        assert call_count == 3  # Initial + 2 retries
    
    def test_retry_with_different_exceptions(self):
        """Test retry behavior with different exception types."""
        call_count = 0
        
        @error_utils.retry_with_exponential_backoff(
            max_retries=2, 
            base_delay=0.1,
            exceptions=(ValueError, ConnectionError)
        )
        def selective_retry_func():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ValueError("First failure")
            elif call_count == 2:
                raise ConnectionError("Second failure") 
            elif call_count == 3:
                raise RuntimeError("Third failure - different type")
            return "success"
        
        # Should not retry RuntimeError since it's not in exceptions tuple
        with pytest.raises(RuntimeError):
            asyncio.run(selective_retry_func())
        
        assert call_count == 3  # 2 retries for ValueError/ConnectionError + 1 for RuntimeError
    
    def test_exponential_backoff_timing(self):
        """Test that exponential backoff delays increase correctly."""
        call_times = []
        
        @error_utils.retry_with_exponential_backoff(max_retries=3, base_delay=0.1)
        def timing_test_func():
            call_times.append(time.time())
            if len(call_times) < 4:
                raise ValueError("Still failing")
            return "success"
        
        start_time = time.time()
        result = asyncio.run(timing_test_func())
        
        assert result == "success"
        assert len(call_times) == 4
        
        # Verify exponential backoff delays (approximately)
        delays = [call_times[i] - call_times[i-1] for i in range(1, len(call_times))]
        
        # Allow some tolerance for timing variations
        assert delays[0] >= 0.1  # First retry: ~0.1s
        assert delays[1] >= 0.2  # Second retry: ~0.2s  
        assert delays[2] >= 0.4  # Third retry: ~0.4s
    
    def test_max_delay_limit(self):
        """Test that delays don't exceed max_delay."""
        @error_utils.retry_with_exponential_backoff(
            max_retries=10, 
            base_delay=1.0, 
            max_delay=2.0
        )
        def max_delay_test():
            raise ValueError("Always fails")
        
        start_time = time.time()
        
        with pytest.raises(ValueError):
            asyncio.run(max_delay_test())
        
        total_time = time.time() - start_time
        
        # With max_delay=2.0, even with 10 retries, it shouldn't take too long
        # Approximate maximum: 2s * 10 retries = 20s plus some tolerance
        assert total_time < 25  # Allow some tolerance
    
    def test_retry_failure_after_max_attempts(self):
        """Test that function fails after maximum retry attempts."""
        @error_utils.retry_with_exponential_backoff(max_retries=2, base_delay=0.1)
        def always_failing_func():
            raise ConnectionError("Always fails")
        
        with pytest.raises(ConnectionError, match="Always fails"):
            asyncio.run(always_failing_func())


class TestDatabaseErrorHandling:
    """Test suite for database error handling decorator."""
    
    @pytest.fixture
    def mock_database_operation(self):
        """Mock database operation function."""
        return MagicMock()
    
    def test_successful_database_operation(self, mock_database_operation):
        """Test successful database operation without errors."""
        mock_database_operation.return_value = {"id": 1, "data": "test"}
        
        @error_utils.handle_database_errors("user_creation")
        def create_user():
            return mock_database_operation()
        
        result = asyncio.run(create_user())
        
        assert result == {"id": 1, "data": "test"}
        assert mock_database_operation.call_count == 1
    
    @pytest.mark.asyncio
    async def test_database_connection_error_categorization(self):
        """Test categorization of database connection errors."""
        @error_utils.handle_database_errors("connection_test")
        async def failing_connection():
            raise Exception("ConnectionTimeoutError: Database connection failed")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(Exception):
                await failing_connection()
            
            # Verify error was logged with correct category
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert "Database operation failed: connection_test" in call_args[0][0]
            assert call_args[0][1]["error_category"] == "database_connection"
    
    def test_database_integrity_error_categorization(self):
        """Test categorization of database integrity errors."""
        @error_utils.handle_database_errors("integrity_test")
        def integrity_violation():
            raise Exception("IntegrityConstraintViolation: Duplicate key")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(Exception):
                asyncio.run(integrity_violation())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert call_args[0][1]["error_category"] == "database_integrity"
    
    def test_database_syntax_error_categorization(self):
        """Test categorization of SQL syntax errors."""
        @error_utils.handle_database_errors("syntax_test")
        def sql_syntax_error():
            raise Exception("SQLSyntaxError: Invalid SQL statement")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(Exception):
                asyncio.run(sql_syntax_error())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert call_args[0][1]["error_category"] == "database_query"
    
    def test_general_database_error_categorization(self):
        """Test categorization of general database errors."""
        @error_utils.handle_database_errors("general_test")
        def general_db_error():
            raise Exception("UnknownDatabaseError: Something went wrong")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(Exception):
                asyncio.run(general_db_error())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert call_args[0][1]["error_category"] == "database_general"


class TestFileOperationHandling:
    """Test suite for file operation error handling decorator."""
    
    @pytest.fixture
    def temp_file(self):
        """Create a temporary file for testing."""
        with tempfile.NamedTemporaryFile(mode='w+', delete=False) as f:
            f.write("test content")
            temp_path = f.name
        
        yield Path(temp_path)
        
        # Cleanup
        if Path(temp_path).exists():
            Path(temp_path).unlink()
    
    def test_successful_file_operation(self, temp_file):
        """Test successful file operation without errors."""
        @error_utils.handle_file_operations("file_read")
        def read_file():
            return temp_file.read_text()
        
        result = asyncio.run(read_file())
        assert result == "test content"
    
    def test_file_not_found_error_handling(self):
        """Test handling of FileNotFoundError."""
        @error_utils.handle_file_operations("missing_file_read")
        def read_missing_file():
            return Path("/nonexistent/file.txt").read_text()
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(FileNotFoundError):
                asyncio.run(read_missing_file())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert "File not found during missing_file_read" in call_args[0][0]
            assert call_args[0][1]["error_type"] == "file_not_found"
    
    def test_permission_error_handling(self):
        """Test handling of PermissionError."""
        @error_utils.handle_file_operations("permission_test")
        def permission_denied_operation():
            # Simulate permission error
            raise PermissionError("Permission denied: /root/restricted.txt")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(PermissionError):
                asyncio.run(permission_denied_operation())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert "Permission denied during permission_test" in call_args[0][0]
            assert call_args[0][1]["error_type"] == "permission_denied"
    
    def test_os_error_handling(self):
        """Test handling of general OS errors."""
        @error_utils.handle_file_operations("os_error_test")
        def os_error_operation():
            raise OSError("Device or resource busy")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(OSError):
                asyncio.run(os_error_operation())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert "OS error during os_error_test" in call_args[0][0]
            assert call_args[0][1]["error_type"] == "os_error"
    
    @pytest.mark.asyncio
    async def test_async_file_operation_error_handling(self):
        """Test error handling with async file operations."""
        @error_utils.handle_file_operations("async_file_test")
        async def async_file_operation():
            raise FileNotFoundError("Async file operation failed")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(FileNotFoundError):
                await async_file_operation()
            
            mock_log.assert_called_once()


class TestAPICallHandling:
    """Test suite for external API call error handling decorator."""
    
    @pytest.mark.asyncio
    async def test_successful_api_call_logging(self):
        """Test logging of successful API calls."""
        @error_utils.handle_api_calls("test_service", timeout_seconds=10)
        async def successful_api_call():
            await asyncio.sleep(0.1)  # Simulate API call duration
            return {"status": "success", "data": "response"}
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            result = await successful_api_call()
            
            assert result == {"status": "success", "data": "response"}
            
            # Verify success was logged
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert "API call successful: test_service" in call_args[0][0]
            assert call_args[0][1]["status"] == "success"
            assert call_args[0][1]["duration_seconds"] > 0
    
    @pytest.mark.asyncio 
    async def test_api_timeout_handling(self):
        """Test handling of API call timeouts."""
        @error_utils.handle_api_calls("slow_service", timeout_seconds=0.1)
        async def slow_api_call():
            await asyncio.sleep(0.5)  # Longer than timeout
            return "should not reach here"
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(asyncio.TimeoutError):
                await slow_api_call()
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert "API call timeout: slow_service" in call_args[0][0]
            assert call_args[0][1]["error_type"] == "timeout"
            assert call_args[0][1]["timeout_seconds"] == 0.1
    
    def test_api_error_categorization_authentication(self):
        """Test categorization of authentication API errors."""
        @error_utils.handle_api_calls("auth_service")
        def auth_error_call():
            raise Exception("AuthenticationError: Invalid API key (401)")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(Exception):
                asyncio.run(auth_error_call())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert call_args[0][1]["error_category"] == "api_authentication"
    
    def test_api_error_categorization_rate_limit(self):
        """Test categorization of rate limiting API errors."""
        @error_utils.handle_api_calls("rate_limited_service")
        def rate_limit_error():
            raise Exception("RateLimitError: Too many requests (429)")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(Exception):
                asyncio.run(rate_limit_error())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert call_args[0][1]["error_category"] == "api_rate_limit"
    
    def test_api_error_categorization_client_error(self):
        """Test categorization of client API errors."""
        @error_utils.handle_api_calls("validation_service")
        def client_error():
            raise Exception("ValidationError: Bad request (400)")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(Exception):
                asyncio.run(client_error())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert call_args[0][1]["error_category"] == "api_client_error"
    
    def test_api_error_categorization_server_error(self):
        """Test categorization of server API errors."""
        @error_utils.handle_api_calls("unstable_service")
        def server_error():
            raise Exception("ServerError: Internal server error (500)")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(Exception):
                asyncio.run(server_error())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert call_args[0][1]["error_category"] == "api_server_error"
    
    def test_api_error_categorization_connection(self):
        """Test categorization of connection API errors."""
        @error_utils.handle_api_calls("unreachable_service")
        def connection_error():
            raise Exception("ConnectionError: Unable to connect to service")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(Exception):
                asyncio.run(connection_error())
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert call_args[0][1]["error_category"] == "api_connection"


class TestSafeExecuteUtility:
    """Test suite for safe execute utility function."""
    
    def test_safe_execute_success(self):
        """Test safe execution of successful operation."""
        def successful_operation():
            return "operation completed"
        
        result = error_utils.safe_execute(successful_operation, operation_name="test_op")
        
        assert result == "operation completed"
    
    def test_safe_execute_with_fallback(self):
        """Test safe execution with fallback value on error."""
        def failing_operation():
            raise ValueError("Operation failed")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            result = error_utils.safe_execute(
                failing_operation,
                fallback_value="fallback_result",
                operation_name="failing_op",
                suppress_exceptions=True
            )
            
            assert result == "fallback_result"
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert "Safe execution failed: failing_op" in call_args[0][0]
            assert call_args[0][1]["fallback_used"] is True
            assert call_args[0][1]["suppress_exceptions"] is True
    
    def test_safe_execute_without_suppression(self):
        """Test safe execution without exception suppression."""
        def failing_operation():
            raise RuntimeError("Critical error")
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(RuntimeError, match="Critical error"):
                error_utils.safe_execute(
                    failing_operation,
                    fallback_value="fallback",
                    operation_name="critical_op",
                    suppress_exceptions=False
                )
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert call_args[0][1]["suppress_exceptions"] is False
    
    def test_safe_execute_no_fallback_with_suppression(self):
        """Test safe execution with suppression but no fallback value."""
        def failing_operation():
            raise Exception("Error without fallback")
        
        result = error_utils.safe_execute(
            failing_operation,
            operation_name="no_fallback_op",
            suppress_exceptions=True
        )
        
        assert result is None  # Default fallback is None


class TestInputValidationUtility:
    """Test suite for input validation and sanitization utility."""
    
    def test_string_sanitization(self):
        """Test sanitization of string input."""
        sensitive_string = "User password is secret123 and API key is sk-test456"
        
        with patch('app.utils.error_handling.sanitize_for_logging') as mock_sanitize:
            mock_sanitize.return_value = "User password is [REDACTED] and API key is [API_KEY_REDACTED]"
            
            result = error_utils.validate_and_sanitize_input(
                sensitive_string,
                operation_name="string_test"
            )
            
            mock_sanitize.assert_called_once_with(sensitive_string)
            assert "[REDACTED]" in result
            assert "[API_KEY_REDACTED]" in result
    
    def test_dict_sanitization(self):
        """Test sanitization of dictionary input."""
        sensitive_dict = {
            "username": "testuser",
            "password": "secret123",
            "api_key": "sk-test456"
        }
        
        with patch('app.utils.error_handling.secure_error_handler.sanitize_dict') as mock_sanitize_dict:
            mock_sanitize_dict.return_value = {
                "username": "testuser",
                "password": "[REDACTED]",
                "api_key": "[API_KEY_REDACTED]"
            }
            
            result = error_utils.validate_and_sanitize_input(
                sensitive_dict,
                operation_name="dict_test"
            )
            
            mock_sanitize_dict.assert_called_once_with(sensitive_dict)
            assert result["password"] == "[REDACTED]"
            assert result["api_key"] == "[API_KEY_REDACTED]"
    
    def test_validation_rules_max_length(self):
        """Test validation rule for maximum length."""
        long_string = "x" * 1000
        
        with pytest.raises(ValueError, match="Input exceeds maximum length of 100"):
            error_utils.validate_and_sanitize_input(
                long_string,
                validation_rules={"max_length": 100},
                operation_name="length_test"
            )
    
    def test_validation_rules_required_fields(self):
        """Test validation rule for required fields."""
        incomplete_data = {
            "username": "testuser",
            "email": "test@example.com"
            # Missing required "password" field
        }
        
        with pytest.raises(ValueError, match="Required field 'password' is missing"):
            error_utils.validate_and_sanitize_input(
                incomplete_data,
                validation_rules={"required_fields": ["username", "email", "password"]},
                operation_name="required_fields_test"
            )
    
    def test_validation_rules_success(self):
        """Test successful validation with all rules satisfied."""
        valid_data = {
            "username": "testuser",
            "email": "test@example.com", 
            "password": "validpassword"
        }
        
        result = error_utils.validate_and_sanitize_input(
            valid_data,
            validation_rules={
                "required_fields": ["username", "email", "password"],
                "max_length": 1000
            },
            operation_name="success_test"
        )
        
        assert result["username"] == "testuser"
        assert result["email"] == "test@example.com"
        # Password should be sanitized but structure maintained
        assert "password" in result
    
    def test_validation_error_logging(self):
        """Test that validation errors are properly logged."""
        invalid_data = {"incomplete": "data"}
        
        with patch('app.utils.error_handling.secure_log_error') as mock_log:
            with pytest.raises(ValueError):
                error_utils.validate_and_sanitize_input(
                    invalid_data,
                    validation_rules={"required_fields": ["required_field"]},
                    operation_name="validation_error_test"
                )
            
            mock_log.assert_called_once()
            call_args = mock_log.call_args
            assert "Input validation failed: validation_error_test" in call_args[0][0]
            assert call_args[0][1]["operation"] == "validation_error_test"


class TestConvenienceFunctions:
    """Test suite for convenience functions and instances."""
    
    def test_validate_file_upload_success(self):
        """Test successful file upload validation."""
        valid_file_data = {
            "filename": "test.txt",
            "content_type": "text/plain",
            "size": 1024,
            "content": "file content"
        }
        
        result = validate_file_upload(valid_file_data)
        
        assert result["filename"] == "test.txt"
        assert result["content_type"] == "text/plain"
        assert result["size"] == 1024
    
    def test_validate_file_upload_missing_fields(self):
        """Test file upload validation with missing required fields."""
        invalid_file_data = {
            "filename": "test.txt",
            "size": 1024
            # Missing content_type
        }
        
        with pytest.raises(ValueError, match="Required field 'content_type' is missing"):
            validate_file_upload(invalid_file_data)
    
    def test_validate_query_input_success(self):
        """Test successful query input validation."""
        valid_query_data = {
            "query": "What is the meaning of life?",
            "context": "philosophical",
            "max_results": 5
        }
        
        result = validate_query_input(valid_query_data)
        
        assert result["query"] == "What is the meaning of life?"
        assert result["context"] == "philosophical"
        assert result["max_results"] == 5
    
    def test_validate_query_input_missing_query(self):
        """Test query input validation with missing query field."""
        invalid_query_data = {
            "context": "test",
            "max_results": 5
            # Missing required query field
        }
        
        with pytest.raises(ValueError, match="Required field 'query' is missing"):
            validate_query_input(invalid_query_data)
    
    def test_validate_query_input_too_long(self):
        """Test query input validation with query too long."""
        long_query_data = {
            "query": "x" * 15000  # Exceeds 10k character limit
        }
        
        with pytest.raises(ValueError, match="Input exceeds maximum length"):
            validate_query_input(long_query_data)
    
    def test_convenience_decorators_exist(self):
        """Test that convenience decorator instances exist."""
        assert retry_api_call is not None
        assert handle_db_operation is not None
        assert handle_file_operation is not None
        assert handle_external_api is not None
        
        # Test they are callable
        assert callable(retry_api_call)
        assert callable(handle_db_operation)
        assert callable(handle_file_operation)
        assert callable(handle_external_api)


class TestErrorHandlingIntegration:
    """Integration tests for error handling utilities."""
    
    @pytest.mark.asyncio
    async def test_combined_decorators_integration(self):
        """Test combining multiple error handling decorators."""
        call_count = 0
        
        @retry_api_call  # Retry with exponential backoff
        @handle_external_api("combined_service", timeout_seconds=5)  # API call handling
        async def complex_api_operation():
            nonlocal call_count
            call_count += 1
            
            if call_count < 3:
                raise ConnectionError(f"Connection failed on attempt {call_count}")
            
            return {"status": "success", "attempt": call_count}
        
        with patch('app.utils.error_handling.secure_log_error'):
            result = await complex_api_operation()
            
            assert result["status"] == "success"
            assert result["attempt"] == 3
            assert call_count == 3
    
    def test_service_layer_error_handling_pattern(self):
        """Test error handling pattern for service layer operations."""
        
        @handle_db_operation("user_service")
        def create_user_service(user_data):
            # Simulate validation
            validated_data = validate_query_input({"query": user_data.get("username", "")})
            
            # Simulate database operation that fails
            if not user_data.get("email"):
                raise ValueError("Email is required")
            
            return {"id": 1, "username": validated_data["query"]}
        
        # Test successful creation
        valid_user = {"username": "testuser", "email": "test@example.com"}
        result = asyncio.run(create_user_service(valid_user))
        assert result["username"] == "testuser"
        
        # Test validation failure
        invalid_user = {"email": "test@example.com"}  # Missing username
        with pytest.raises(ValueError, match="Required field 'query' is missing"):
            asyncio.run(create_user_service(invalid_user))
        
        # Test business logic failure
        incomplete_user = {"username": "testuser"}  # Missing email
        with pytest.raises(ValueError, match="Email is required"):
            asyncio.run(create_user_service(incomplete_user))
    
    def test_file_processing_error_handling_pattern(self):
        """Test error handling pattern for file processing operations."""
        
        @handle_file_operation("document_processing")
        def process_document(file_path, file_data):
            # Validate file data
            validated_file = validate_file_upload(file_data)
            
            # Simulate file reading
            if not Path(file_path).exists():
                raise FileNotFoundError(f"File not found: {file_path}")
            
            # Simulate processing
            return {
                "processed": True,
                "filename": validated_file["filename"],
                "size": validated_file["size"]
            }
        
        # Create temporary file for testing
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_path = temp_file.name
        
        try:
            # Test successful processing
            valid_file_data = {
                "filename": "test.txt",
                "content_type": "text/plain", 
                "size": 1024
            }
            
            result = asyncio.run(process_document(temp_path, valid_file_data))
            assert result["processed"] is True
            assert result["filename"] == "test.txt"
            
            # Test with invalid file data
            invalid_file_data = {"filename": "test.txt"}  # Missing required fields
            with pytest.raises(ValueError, match="Required field"):
                asyncio.run(process_document(temp_path, invalid_file_data))
            
            # Test with nonexistent file
            with pytest.raises(FileNotFoundError):
                asyncio.run(process_document("/nonexistent/file.txt", valid_file_data))
        
        finally:
            # Cleanup
            if Path(temp_path).exists():
                Path(temp_path).unlink()


class TestErrorHandlingPerformance:
    """Performance tests for error handling utilities."""
    
    def test_decorator_performance_overhead(self):
        """Test that error handling decorators have minimal performance overhead."""
        
        # Test function without decorators
        def simple_function():
            return "result"
        
        # Test function with multiple decorators
        @error_utils.retry_with_exponential_backoff(max_retries=1, base_delay=0.001)
        @error_utils.handle_api_calls("perf_test")
        def decorated_function():
            return "result"
        
        # Measure performance
        iterations = 1000
        
        # Time simple function
        start_time = time.time()
        for _ in range(iterations):
            simple_function()
        simple_duration = time.time() - start_time
        
        # Time decorated function
        start_time = time.time()
        for _ in range(iterations):
            asyncio.run(decorated_function())
        decorated_duration = time.time() - start_time
        
        # Overhead should be reasonable (less than 10x slower)
        overhead_ratio = decorated_duration / simple_duration if simple_duration > 0 else float('inf')
        assert overhead_ratio < 10, f"Decorator overhead too high: {overhead_ratio}x"
        
        print(f"Performance overhead: {overhead_ratio:.2f}x ({decorated_duration:.4f}s vs {simple_duration:.4f}s)")
    
    def test_validation_performance_with_large_data(self):
        """Test validation performance with large data sets."""
        
        # Create large data structure
        large_data = {
            "items": [{"id": i, "data": f"item_{i}" * 10} for i in range(1000)],
            "metadata": {"total": 1000, "processed": True},
            "content": "x" * 10000  # Large string
        }
        
        start_time = time.time()
        
        result = error_utils.validate_and_sanitize_input(
            large_data,
            validation_rules={"required_fields": ["items", "metadata"]},
            operation_name="large_data_test"
        )
        
        duration = time.time() - start_time
        
        # Should complete validation in reasonable time
        assert duration < 1.0, f"Validation too slow: {duration}s"
        assert result is not None
        
        print(f"Large data validation took: {duration:.4f}s")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])