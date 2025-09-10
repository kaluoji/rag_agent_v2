"""
Comprehensive test suite for Secure Error Handler
Tests sensitive data sanitization, secure logging, and production error responses.
"""

import pytest
import re
import json
import logging
from datetime import datetime
from unittest.mock import MagicMock, patch, Mock
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse

from app.core.secure_error_handler import (
    SecureErrorHandler,
    SanitizedErrorResponse,
    secure_error_handler,
    sanitize_for_logging,
    secure_log_error
)


class TestSecureErrorHandler:
    """Test suite for SecureErrorHandler with comprehensive security coverage."""
    
    @pytest.fixture
    def development_handler(self):
        """Create error handler for development environment."""
        return SecureErrorHandler(environment="development")
    
    @pytest.fixture
    def production_handler(self):
        """Create error handler for production environment."""
        return SecureErrorHandler(environment="production")
    
    @pytest.fixture
    def mock_request(self):
        """Create mock FastAPI request for testing."""
        request = Mock(spec=Request)
        request.method = "POST"
        request.url.path = "/api/test"
        request.query_params = {}
        request.headers = {"user-agent": "test-client"}
        request.client.host = "192.168.1.100"
        return request
    
    @pytest.fixture
    def sensitive_data_samples(self):
        """Sample data containing sensitive information for sanitization testing."""
        return {
            "openai_key": "Error with API key: sk-1234567890abcdef1234567890abcdef12345678901234567890abcdef",
            "jwt_token": "Invalid token: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
            "bearer_token": "Authorization failed: Bearer abc123def456ghi789",
            "database_url": "Connection failed: postgresql://user:password@localhost:5432/mydb",
            "redis_url": "Redis error: redis://user:pass@redis.example.com:6379",
            "supabase_url": "API error: https://myproject.supabase.co/rest/v1/table",
            "password_field": '{"password": "mysecretpassword", "confirm": "mysecretpassword"}',
            "user_info": "Failed for user_id=12345 and user=johndoe",
            "file_path": "File not found: /home/username/sensitive/data.txt",
            "email": "Send failed to john.doe@company.com",
            "credit_card": "Invalid card: 4532-1234-5678-9012",
            "ssn": "SSN validation failed: 123-45-6789",
            "secret_key": "Encryption failed with key: 'dGVzdC1zZWNyZXQta2V5LWZvci1lbmNyeXB0aW9u'"
        }
    
    # SECURITY TEST: Sensitive Data Sanitization
    
    def test_sanitize_openai_api_key(self, development_handler, sensitive_data_samples):
        """Test sanitization of OpenAI API keys."""
        original = sensitive_data_samples["openai_key"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "sk-" not in sanitized
        assert "[OPENAI_API_KEY_REDACTED]" in sanitized
        assert "Error with API key:" in sanitized  # Keep context
    
    def test_sanitize_jwt_token(self, development_handler, sensitive_data_samples):
        """Test sanitization of JWT tokens."""
        original = sensitive_data_samples["jwt_token"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "eyJ" not in sanitized  # JWT header should be gone
        assert "[JWT_TOKEN_REDACTED]" in sanitized
        assert "Invalid token:" in sanitized  # Keep context
    
    def test_sanitize_bearer_token(self, development_handler, sensitive_data_samples):
        """Test sanitization of Bearer tokens."""
        original = sensitive_data_samples["bearer_token"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "abc123" not in sanitized
        assert "Bearer [TOKEN_REDACTED]" in sanitized
        assert "Authorization failed:" in sanitized
    
    def test_sanitize_database_connection_string(self, development_handler, sensitive_data_samples):
        """Test sanitization of database connection strings."""
        original = sensitive_data_samples["database_url"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "user:password" not in sanitized
        assert "postgresql://[REDACTED]/[DATABASE]" in sanitized
        assert "Connection failed:" in sanitized
    
    def test_sanitize_redis_url(self, development_handler, sensitive_data_samples):
        """Test sanitization of Redis URLs."""
        original = sensitive_data_samples["redis_url"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "user:pass" not in sanitized
        assert "redis://[REDACTED]" in sanitized
        assert "Redis error:" in sanitized
    
    def test_sanitize_password_fields(self, development_handler, sensitive_data_samples):
        """Test sanitization of password fields in JSON."""
        original = sensitive_data_samples["password_field"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "mysecretpassword" not in sanitized
        assert '"password": "[REDACTED]"' in sanitized
        assert '"confirm": "mysecretpassword"' in sanitized  # Only 'password' key sanitized
    
    def test_sanitize_user_identifiers(self, development_handler, sensitive_data_samples):
        """Test sanitization of user identifiers."""
        original = sensitive_data_samples["user_info"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "12345" not in sanitized or "user_id=[REDACTED]" in sanitized
        assert "johndoe" not in sanitized or "user=[REDACTED]" in sanitized
    
    def test_sanitize_file_paths(self, development_handler, sensitive_data_samples):
        """Test sanitization of sensitive file paths."""
        original = sensitive_data_samples["file_path"]
        sanitized = development_handler.sanitize_text(original)
        
        # Should redact username in path
        assert "/home/username/" not in sanitized or "/home/[REDACTED]" in sanitized
        assert "File not found:" in sanitized
    
    def test_sanitize_email_addresses(self, development_handler, sensitive_data_samples):
        """Test sanitization of email addresses."""
        original = sensitive_data_samples["email"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "john.doe@company.com" not in sanitized
        assert "[EMAIL_REDACTED]" in sanitized
        assert "Send failed to" in sanitized
    
    def test_sanitize_credit_card_numbers(self, development_handler, sensitive_data_samples):
        """Test sanitization of credit card numbers."""
        original = sensitive_data_samples["credit_card"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "4532-1234-5678-9012" not in sanitized
        assert "[CARD_NUMBER_REDACTED]" in sanitized
        assert "Invalid card:" in sanitized
    
    def test_sanitize_ssn(self, development_handler, sensitive_data_samples):
        """Test sanitization of Social Security Numbers."""
        original = sensitive_data_samples["ssn"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "123-45-6789" not in sanitized
        assert "[SSN_REDACTED]" in sanitized
        assert "SSN validation failed:" in sanitized
    
    def test_sanitize_generic_secrets(self, development_handler, sensitive_data_samples):
        """Test sanitization of generic base64-like secrets."""
        original = sensitive_data_samples["secret_key"]
        sanitized = development_handler.sanitize_text(original)
        
        assert "dGVzdC1zZWNyZXQta2V5LWZvci1lbmNyeXB0aW9u" not in sanitized
        assert "[SECRET_REDACTED]" in sanitized
        assert "Encryption failed with key:" in sanitized
    
    # SECURITY TEST: Dictionary Sanitization
    
    def test_sanitize_dict_recursive(self, development_handler):
        """Test recursive sanitization of nested dictionaries."""
        sensitive_dict = {
            "user": {
                "id": "user-123",
                "email": "test@example.com",
                "password": "secretpass",
                "config": {
                    "api_key": "sk-1234567890abcdef1234567890abcdef12345678901234567890abcdef",
                    "database_url": "postgresql://user:pass@localhost/db"
                }
            },
            "tokens": [
                "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.signature",
                "Bearer abc123def456"
            ]
        }
        
        sanitized = development_handler.sanitize_dict(sensitive_dict)
        
        # Check nested sanitization
        assert sanitized["user"]["email"] == "[EMAIL_REDACTED]"
        assert sanitized["user"]["password"] == "[REDACTED]"
        assert "[OPENAI_API_KEY_REDACTED]" in sanitized["user"]["config"]["api_key"]
        assert "postgresql://[REDACTED]/[DATABASE]" in sanitized["user"]["config"]["database_url"]
        
        # Check list sanitization
        assert "[JWT_TOKEN_REDACTED]" in sanitized["tokens"][0]
        assert "Bearer [TOKEN_REDACTED]" in sanitized["tokens"][1]
    
    def test_sanitize_dict_with_non_string_values(self, development_handler):
        """Test dictionary sanitization handles non-string values properly."""
        mixed_dict = {
            "string_key": "sk-1234567890abcdef1234567890abcdef12345678901234567890abcdef",
            "int_key": 12345,
            "float_key": 3.14159,
            "bool_key": True,
            "null_key": None,
            "list_key": ["item1", "sk-test", 42],
            "nested": {
                "password": "secret123",
                "count": 100
            }
        }
        
        sanitized = development_handler.sanitize_dict(mixed_dict)
        
        # String values should be sanitized
        assert "[OPENAI_API_KEY_REDACTED]" in sanitized["string_key"]
        
        # Non-string values should be preserved
        assert sanitized["int_key"] == 12345
        assert sanitized["float_key"] == 3.14159
        assert sanitized["bool_key"] is True
        assert sanitized["null_key"] is None
        
        # List items should be sanitized if strings
        assert "[OPENAI_API_KEY_REDACTED]" in str(sanitized["list_key"])
        assert 42 in sanitized["list_key"]
        
        # Nested objects should be sanitized
        assert sanitized["nested"]["password"] == "[REDACTED]"
        assert sanitized["nested"]["count"] == 100
    
    # SECURITY TEST: Error Categorization
    
    def test_error_categorization_authentication(self, development_handler):
        """Test categorization of authentication-related errors."""
        auth_errors = [
            Exception("AuthenticationError: Invalid credentials"),
            Exception("CredentialException: Token expired"),
            ValueError("Invalid auth token format")
        ]
        
        for error in auth_errors:
            category = development_handler.get_error_category(error)
            assert category == "authentication"
    
    def test_error_categorization_authorization(self, development_handler):
        """Test categorization of authorization-related errors."""
        auth_errors = [
            Exception("PermissionError: Access denied"),
            Exception("ForbiddenException: Insufficient privileges")
        ]
        
        for error in auth_errors:
            category = development_handler.get_error_category(error)
            assert category == "authorization"
    
    def test_error_categorization_validation(self, development_handler):
        """Test categorization of validation errors."""
        validation_errors = [
            ValueError("Invalid input format"),
            Exception("ValidationError: Field required")
        ]
        
        for error in validation_errors:
            category = development_handler.get_error_category(error)
            assert category == "validation"
    
    def test_error_categorization_database(self, development_handler):
        """Test categorization of database errors."""
        db_errors = [
            Exception("DatabaseError: Connection failed"),
            Exception("SQLError: Syntax error in query")
        ]
        
        for error in db_errors:
            category = development_handler.get_error_category(error)
            assert category == "database"
    
    def test_error_categorization_external_api(self, development_handler):
        """Test categorization of external API errors."""
        api_errors = [
            Exception("ConnectionError: Unable to connect"),
            Exception("TimeoutError: Request timed out")
        ]
        
        for error in api_errors:
            category = development_handler.get_error_category(error)
            assert category == "external_api"
    
    def test_error_categorization_default(self, development_handler):
        """Test default categorization for unknown error types."""
        unknown_error = Exception("UnknownError: Something went wrong")
        category = development_handler.get_error_category(unknown_error)
        assert category == "internal"
    
    # SECURITY TEST: Production vs Development Error Responses
    
    def test_create_error_response_production(self, production_handler):
        """Test error response creation in production environment."""
        error = Exception("Database connection failed with credentials user:pass@localhost")
        request_id = "req_123456"
        
        error_response, status_code = production_handler.create_error_response(
            error, request_id=request_id, status_code=500
        )
        
        assert status_code == 500
        assert error_response["error"] == "internal"
        
        # Should use generic message in production
        assert "Database connection failed" not in error_response["message"]
        assert error_response["message"] == production_handler.GENERIC_ERROR_MESSAGES["internal"]
        
        # Should include request ID for tracking
        assert error_response["request_id"] == request_id
        assert error_response["error_code"] == "ERR_INTERNAL_500"
        
        # Should include timestamp
        assert "timestamp" in error_response
    
    def test_create_error_response_development(self, development_handler):
        """Test error response creation in development environment."""
        error = Exception("Database connection failed with credentials user:pass@localhost")
        
        error_response, status_code = development_handler.create_error_response(
            error, status_code=500
        )
        
        assert status_code == 500
        assert error_response["error"] == "internal"
        
        # Should include sanitized error message in development
        message = error_response["message"]
        assert "Database connection failed" in message
        assert "user:pass" not in message  # But sanitized
        assert "postgresql://[REDACTED]/[DATABASE]" in message
    
    def test_create_error_response_custom_message(self, production_handler):
        """Test error response with custom message override."""
        error = Exception("Internal database error")
        custom_message = "Service temporarily unavailable"
        
        error_response, status_code = production_handler.create_error_response(
            error, custom_message=custom_message, status_code=503
        )
        
        assert status_code == 503
        assert error_response["message"] == custom_message
        assert error_response["error_code"] == "ERR_INTERNAL_503"
    
    # SECURITY TEST: Secure Logging
    
    def test_log_error_securely_with_context(self, development_handler, mock_request):
        """Test secure error logging with request context."""
        error = Exception("Test error with sensitive data: password=secret123")
        context = {
            "user_id": "user-12345",
            "api_key": "sk-1234567890abcdef1234567890abcdef12345678901234567890abcdef"
        }
        
        with patch('app.core.secure_error_handler.logger') as mock_logger:
            request_id = development_handler.log_error_securely(
                error, request=mock_request, context=context, level="error"
            )
        
        # Should return a request ID
        assert request_id.startswith("req_")
        
        # Should log at error level
        mock_logger.error.assert_called_once()
        
        # Check log content is sanitized
        log_call = mock_logger.error.call_args[0][0]
        assert "password=secret123" not in log_call
        assert "password=[REDACTED]" in log_call
        assert "[OPENAI_API_KEY_REDACTED]" in log_call
        
        # Should include request information
        assert f"req_{" in log_call
        assert mock_request.method in log_call
        assert mock_request.url.path in log_call
    
    def test_log_error_securely_no_request(self, development_handler):
        """Test secure error logging without request context."""
        error = Exception("Error with JWT: eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9")
        
        with patch('app.core.secure_error_handler.logger') as mock_logger:
            request_id = development_handler.log_error_securely(error, level="warning")
        
        assert request_id.startswith("req_")
        mock_logger.warning.assert_called_once()
        
        log_call = mock_logger.warning.call_args[0][0]
        assert "[JWT_TOKEN_REDACTED]" in log_call
    
    def test_log_error_securely_production_no_stack_trace(self, production_handler):
        """Test that stack traces are not logged in production."""
        error = Exception("Production error")
        
        with patch('app.core.secure_error_handler.logger') as mock_logger:
            production_handler.log_error_securely(error)
        
        log_call = mock_logger.error.call_args[0][0]
        # Should not include stack trace in production
        assert "stack_trace" not in log_call
    
    def test_log_error_securely_development_includes_stack_trace(self, development_handler):
        """Test that sanitized stack traces are logged in development."""
        error = Exception("Development error with password=secret")
        
        with patch('app.core.secure_error_handler.logger') as mock_logger:
            development_handler.log_error_securely(error)
        
        log_call = mock_logger.error.call_args[0][0]
        # Should include sanitized stack trace in development
        assert "stack_trace" in log_call
        assert "password=[REDACTED]" in log_call
    
    # SECURITY TEST: HTTP Exception Handling
    
    def test_handle_http_exception(self, production_handler, mock_request):
        """Test handling of HTTP exceptions with secure response."""
        http_exc = HTTPException(status_code=401, detail="Invalid API key: sk-test123")
        
        with patch('app.core.secure_error_handler.logger') as mock_logger:
            response = production_handler.handle_http_exception(mock_request, http_exc)
        
        assert isinstance(response, JSONResponse)
        assert response.status_code == 401
        
        # Should log the error
        mock_logger.warning.assert_called_once()
        
        # Response should be sanitized
        response_data = json.loads(response.body)
        assert "sk-test123" not in str(response_data)
        
        # Should include security headers
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert "X-Request-ID" in response.headers
    
    def test_handle_general_exception(self, production_handler, mock_request):
        """Test handling of general exceptions with secure response."""
        general_exc = ValueError("Invalid input with email: user@example.com")
        
        with patch('app.core.secure_error_handler.logger') as mock_logger:
            response = production_handler.handle_general_exception(mock_request, general_exc)
        
        assert isinstance(response, JSONResponse)
        assert response.status_code == 500
        
        # Should log at error level
        mock_logger.error.assert_called_once()
        
        # Response should be sanitized
        response_data = json.loads(response.body)
        assert "user@example.com" not in str(response_data)
    
    # SECURITY TEST: Client IP Extraction
    
    def test_get_client_ip_forwarded_header(self, development_handler):
        """Test client IP extraction from X-Forwarded-For header."""
        request = Mock(spec=Request)
        request.headers = {"x-forwarded-for": "192.168.1.100, 10.0.0.1, 172.16.0.1"}
        request.client.host = "127.0.0.1"
        
        client_ip = development_handler._get_client_ip(request)
        
        # Should extract first IP and sanitize if internal
        assert "192.168.1.100" in client_ip or "[REDACTED]" in client_ip
    
    def test_get_client_ip_direct_connection(self, development_handler):
        """Test client IP extraction from direct connection."""
        request = Mock(spec=Request)
        request.headers = {}
        request.client.host = "203.0.113.1"  # Public IP
        
        client_ip = development_handler._get_client_ip(request)
        
        assert "203.0.113.1" in client_ip
    
    def test_get_client_ip_internal_network_sanitization(self, development_handler):
        """Test sanitization of internal network IPs."""
        request = Mock(spec=Request)
        request.headers = {}
        request.client.host = "192.168.1.100"  # Internal IP
        
        client_ip = development_handler._get_client_ip(request)
        
        # Should sanitize internal IPs
        assert "192.168.[REDACTED]" in client_ip


class TestSanitizedErrorResponse:
    """Test suite for SanitizedErrorResponse model."""
    
    def test_error_response_model_creation(self):
        """Test creation of sanitized error response model."""
        response = SanitizedErrorResponse(
            error="validation",
            message="Invalid input data",
            timestamp=datetime.utcnow().isoformat(),
            request_id="req_123456",
            error_code="ERR_VALIDATION_400"
        )
        
        assert response.error == "validation"
        assert response.message == "Invalid input data"
        assert response.request_id == "req_123456"
        assert response.error_code == "ERR_VALIDATION_400"
        assert response.timestamp is not None
    
    def test_error_response_model_optional_fields(self):
        """Test error response model with only required fields."""
        response = SanitizedErrorResponse(
            error="internal",
            message="Something went wrong",
            timestamp=datetime.utcnow().isoformat()
        )
        
        assert response.error == "internal"
        assert response.message == "Something went wrong"
        assert response.request_id is None
        assert response.error_code is None


class TestConvenienceFunctions:
    """Test suite for convenience functions."""
    
    def test_sanitize_for_logging_function(self):
        """Test sanitize_for_logging convenience function."""
        sensitive_data = {
            "password": "secret123",
            "api_key": "sk-1234567890abcdef1234567890abcdef12345678901234567890abcdef"
        }
        
        sanitized = sanitize_for_logging(sensitive_data)
        
        assert sanitized["password"] == "[REDACTED]"
        assert "[OPENAI_API_KEY_REDACTED]" in sanitized["api_key"]
    
    def test_sanitize_for_logging_string(self):
        """Test sanitize_for_logging with string input."""
        sensitive_string = "Error with password=secret and token=sk-test123"
        
        sanitized = sanitize_for_logging(sensitive_string)
        
        assert "password=[REDACTED]" in sanitized
        assert "[OPENAI_API_KEY_REDACTED]" in sanitized
    
    def test_secure_log_error_function(self):
        """Test secure_log_error convenience function."""
        with patch('app.core.secure_error_handler.logger') as mock_logger:
            secure_log_error(
                "Database error with password=secret123",
                context={"user": "testuser", "api_key": "sk-test"}
            )
        
        mock_logger.error.assert_called_once()
        log_call = mock_logger.error.call_args[0][0]
        
        assert "password=[REDACTED]" in log_call
        assert "[OPENAI_API_KEY_REDACTED]" in log_call


class TestSecureErrorHandlerIntegration:
    """Integration tests for secure error handler."""
    
    def test_global_handler_instance(self):
        """Test that global handler instance is properly configured."""
        from app.core.secure_error_handler import secure_error_handler
        
        assert isinstance(secure_error_handler, SecureErrorHandler)
    
    @pytest.mark.integration
    def test_error_handler_with_real_patterns(self):
        """Test error handler with realistic error scenarios."""
        handler = SecureErrorHandler(environment="production")
        
        # Simulate real error scenarios
        realistic_errors = [
            "OpenAI API error: Invalid API key 'sk-1234567890abcdef1234567890abcdef12345678901234567890abcdef'",
            "Database connection failed: postgresql://username:password@db.example.com:5432/app_db",
            "JWT verification failed: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signature",
            "User authentication failed for user@example.com with password 'secretpassword'",
            "Redis connection error: redis://user:pass@cache.example.com:6379/0",
            "File processing error: /home/appuser/uploads/confidential_document.pdf not found"
        ]
        
        for error_msg in realistic_errors:
            error = Exception(error_msg)
            error_response, status_code = handler.create_error_response(error)
            
            # All should return generic production message
            assert error_response["message"] == handler.GENERIC_ERROR_MESSAGES["internal"]
            assert status_code == 500
            
            # Log should be sanitized
            request_id = handler.log_error_securely(error)
            assert request_id.startswith("req_")
    
    @pytest.mark.performance
    def test_sanitization_performance(self):
        """Test sanitization performance with large data."""
        handler = SecureErrorHandler(environment="development")
        
        # Large text with multiple sensitive patterns
        large_text = """
        This is a large error log with multiple sensitive data points.
        API Key: sk-1234567890abcdef1234567890abcdef12345678901234567890abcdef
        JWT Token: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c
        Database: postgresql://user:password@localhost:5432/database
        Email: user@example.com
        Password: mysecretpassword
        File: /home/user/sensitive/file.txt
        """ * 100  # Repeat 100 times for performance testing
        
        import time
        start_time = time.time()
        
        sanitized = handler.sanitize_text(large_text)
        
        end_time = time.time()
        processing_time = end_time - start_time
        
        # Should complete sanitization in reasonable time (< 1 second)
        assert processing_time < 1.0
        
        # Verify sanitization worked
        assert "sk-" not in sanitized
        assert "user:password" not in sanitized
        assert "[OPENAI_API_KEY_REDACTED]" in sanitized
        assert "postgresql://[REDACTED]/[DATABASE]" in sanitized


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])