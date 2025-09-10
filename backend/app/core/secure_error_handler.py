"""
Secure error handling utilities that prevent sensitive data leakage.
Implements comprehensive sanitization of error responses and logging.
"""

import re
import logging
import traceback
import sys
from typing import Any, Dict, List, Optional, Union, Tuple
from datetime import datetime
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)

class SanitizedErrorResponse(BaseModel):
    """Standard sanitized error response model"""
    error: str
    message: str
    timestamp: str
    request_id: Optional[str] = None
    error_code: Optional[str] = None


class SecureErrorHandler:
    """
    Centralized secure error handling that prevents sensitive data leakage.
    
    Key security features:
    - Sanitizes sensitive data patterns from error messages
    - Provides generic error messages in production
    - Logs detailed errors securely for debugging
    - Prevents stack trace exposure to end users
    """
    
    # SECURITY: Patterns to identify and sanitize sensitive data
    SENSITIVE_PATTERNS = [
        # API Keys and tokens
        (r'sk-[a-zA-Z0-9]{48}', '[OPENAI_API_KEY_REDACTED]'),
        (r'eyJ[a-zA-Z0-9_-]+\.eyJ[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+', '[JWT_TOKEN_REDACTED]'),
        (r'Bearer\s+[a-zA-Z0-9_-]+', 'Bearer [TOKEN_REDACTED]'),
        
        # Database connection strings
        (r'postgresql://[^/]+/[^/\s]+', 'postgresql://[REDACTED]/[DATABASE]'),
        (r'redis://[^/\s]+', 'redis://[REDACTED]'),
        (r'supabase\.co/[^/\s]+', 'supabase.co/[REDACTED]'),
        
        # Passwords and secrets
        (r'"password":\s*"[^"]*"', '"password": "[REDACTED]"'),
        (r'"secret":\s*"[^"]*"', '"secret": "[REDACTED]"'),
        (r'"key":\s*"[^"]*"', '"key": "[REDACTED]"'),
        (r'password=\w+', 'password=[REDACTED]'),
        
        # User identifiers that might be sensitive
        (r'user_id[\'"]?\s*[:=]\s*[\'"]?\d+', 'user_id=[REDACTED]'),
        (r'user[\'"]?\s*[:=]\s*[\'"]?[^,\s\'"]+', 'user=[REDACTED]'),
        
        # File paths that might expose system info
        (r'/home/[^/\s]+', '/home/[REDACTED]'),
        (r'C:\\Users\\[^\\]+', 'C:\\Users\\[REDACTED]'),
        (r'/Users/[^/\s]+', '/Users/[REDACTED]'),
        
        # IP addresses (internal networks)
        (r'192\.168\.\d+\.\d+', '192.168.[REDACTED]'),
        (r'10\.\d+\.\d+\.\d+', '10.[REDACTED]'),
        (r'172\.(1[6-9]|2\d|3[01])\.\d+\.\d+', '172.[REDACTED]'),
        
        # Email addresses in some contexts
        (r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', '[EMAIL_REDACTED]'),
        
        # Credit card numbers
        (r'\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b', '[CARD_NUMBER_REDACTED]'),
        
        # Social security numbers
        (r'\b\d{3}-\d{2}-\d{4}\b', '[SSN_REDACTED]'),
        
        # Generic secrets in various formats
        (r'[\'"][a-zA-Z0-9+/]{32,}[=]*[\'"]', '"[SECRET_REDACTED]"'),
    ]
    
    # Generic error messages for production
    GENERIC_ERROR_MESSAGES = {
        'authentication': 'Authentication failed. Please check your credentials.',
        'authorization': 'You do not have permission to access this resource.',
        'validation': 'The request contains invalid data. Please check your input.',
        'database': 'A database error occurred. Please try again later.',
        'external_api': 'An external service is currently unavailable. Please try again later.',
        'internal': 'An internal server error occurred. Please contact support.',
        'rate_limit': 'Too many requests. Please slow down and try again later.',
        'file_processing': 'Error processing the uploaded file. Please check the file format.',
        'default': 'An error occurred while processing your request. Please try again.'
    }
    
    def __init__(self, environment: str = "development"):
        self.environment = environment
        self.is_production = environment.lower() == "production"
        
    def sanitize_text(self, text: str) -> str:
        """
        Sanitize sensitive data from text using regex patterns.
        
        Args:
            text: Text to sanitize
            
        Returns:
            Sanitized text with sensitive data replaced
        """
        if not isinstance(text, str):
            text = str(text)
            
        sanitized = text
        for pattern, replacement in self.SENSITIVE_PATTERNS:
            sanitized = re.sub(pattern, replacement, sanitized, flags=re.IGNORECASE)
            
        return sanitized
    
    def sanitize_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Recursively sanitize sensitive data from dictionary.
        
        Args:
            data: Dictionary to sanitize
            
        Returns:
            Sanitized dictionary
        """
        if not isinstance(data, dict):
            return data
            
        sanitized = {}
        for key, value in data.items():
            # Sanitize key names that might be sensitive
            clean_key = self.sanitize_text(key) if isinstance(key, str) else key
            
            if isinstance(value, dict):
                sanitized[clean_key] = self.sanitize_dict(value)
            elif isinstance(value, list):
                sanitized[clean_key] = [self.sanitize_dict(item) if isinstance(item, dict) 
                                       else self.sanitize_text(str(item)) if isinstance(item, str)
                                       else item for item in value]
            elif isinstance(value, str):
                sanitized[clean_key] = self.sanitize_text(value)
            else:
                sanitized[clean_key] = value
                
        return sanitized
    
    def get_error_category(self, exception: Exception) -> str:
        """
        Categorize exception type for appropriate error message selection.
        
        Args:
            exception: Exception to categorize
            
        Returns:
            Error category string
        """
        exception_type = type(exception).__name__.lower()
        
        if "auth" in exception_type or "credential" in exception_type:
            return "authentication"
        elif "permission" in exception_type or "forbidden" in exception_type:
            return "authorization"
        elif "validation" in exception_type or "value" in exception_type:
            return "validation"
        elif "database" in exception_type or "sql" in exception_type:
            return "database"
        elif "connection" in exception_type or "timeout" in exception_type:
            return "external_api"
        elif "rate" in exception_type or "limit" in exception_type:
            return "rate_limit"
        elif "file" in exception_type or "upload" in exception_type:
            return "file_processing"
        else:
            return "internal"
    
    def create_error_response(
        self,
        exception: Exception,
        request_id: Optional[str] = None,
        status_code: int = 500,
        custom_message: Optional[str] = None
    ) -> Tuple[Dict[str, Any], int]:
        """
        Create a secure error response with appropriate sanitization.
        
        Args:
            exception: The exception that occurred
            request_id: Optional request ID for tracking
            status_code: HTTP status code
            custom_message: Custom error message override
            
        Returns:
            Tuple of (error_response_dict, status_code)
        """
        error_category = self.get_error_category(exception)
        
        if self.is_production:
            # SECURITY: Use generic messages in production
            error_message = (custom_message or 
                           self.GENERIC_ERROR_MESSAGES.get(error_category, 
                           self.GENERIC_ERROR_MESSAGES['default']))
            error_detail = "Contact support if the problem persists"
        else:
            # Development: Provide more detail but still sanitized
            error_message = custom_message or str(exception)
            error_message = self.sanitize_text(error_message)
            error_detail = f"Exception type: {type(exception).__name__}"
        
        # Create standardized error response
        error_response = SanitizedErrorResponse(
            error=error_category,
            message=error_message,
            timestamp=datetime.utcnow().isoformat(),
            request_id=request_id,
            error_code=f"ERR_{error_category.upper()}_{status_code}"
        )
        
        return error_response.dict(), status_code
    
    def log_error_securely(
        self,
        exception: Exception,
        request: Optional[Request] = None,
        context: Optional[Dict[str, Any]] = None,
        level: str = "error"
    ) -> str:
        """
        Log error details securely without exposing sensitive data.
        
        Args:
            exception: Exception to log
            request: Optional request object
            context: Additional context for logging
            level: Logging level (error, warning, critical)
            
        Returns:
            Generated request ID for tracking
        """
        request_id = f"req_{int(datetime.utcnow().timestamp())}_{id(exception)}"
        
        # Prepare secure log context
        log_context = {
            "request_id": request_id,
            "exception_type": type(exception).__name__,
            "timestamp": datetime.utcnow().isoformat(),
        }
        
        # Add request information if available
        if request:
            log_context.update({
                "method": request.method,
                "path": request.url.path,
                "query_params": dict(request.query_params) if request.query_params else {},
                "client_ip": self._get_client_ip(request),
                "user_agent": request.headers.get("user-agent", "unknown")[:200]  # Limit length
            })
        
        # Add additional context if provided
        if context:
            sanitized_context = self.sanitize_dict(context)
            log_context.update(sanitized_context)
        
        # Sanitize exception message
        sanitized_message = self.sanitize_text(str(exception))
        log_context["error_message"] = sanitized_message
        
        # Add stack trace for non-production environments
        if not self.is_production:
            stack_trace = ''.join(traceback.format_exception(
                type(exception), exception, exception.__traceback__
            ))
            log_context["stack_trace"] = self.sanitize_text(stack_trace)
        
        # Log at appropriate level
        log_method = getattr(logger, level.lower(), logger.error)
        log_method(f"Secure error log - {request_id}: {log_context}")
        
        return request_id
    
    def _get_client_ip(self, request: Request) -> str:
        """Extract client IP safely"""
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            # Take first IP and sanitize if it's internal
            client_ip = forwarded_for.split(",")[0].strip()
            return self.sanitize_text(client_ip)
        
        client_ip = request.client.host if request.client else "unknown"
        return self.sanitize_text(client_ip)
    
    def handle_http_exception(self, request: Request, exc: HTTPException) -> JSONResponse:
        """
        Handle HTTPException with secure error response.
        
        Args:
            request: FastAPI Request object
            exc: HTTPException to handle
            
        Returns:
            JSONResponse with sanitized error data
        """
        request_id = self.log_error_securely(exc, request, level="warning")
        
        error_response, status_code = self.create_error_response(
            exc, 
            request_id=request_id, 
            status_code=exc.status_code,
            custom_message=exc.detail if not self.is_production else None
        )
        
        return JSONResponse(
            status_code=status_code,
            content=error_response,
            headers={
                "X-Request-ID": request_id,
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff"
            }
        )
    
    def handle_general_exception(self, request: Request, exc: Exception) -> JSONResponse:
        """
        Handle general exceptions with secure error response.
        
        Args:
            request: FastAPI Request object
            exc: Exception to handle
            
        Returns:
            JSONResponse with sanitized error data
        """
        request_id = self.log_error_securely(exc, request, level="error")
        
        error_response, status_code = self.create_error_response(
            exc, 
            request_id=request_id,
            status_code=500
        )
        
        return JSONResponse(
            status_code=status_code,
            content=error_response,
            headers={
                "X-Request-ID": request_id,
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff"
            }
        )


# Global instances
from app.core.config import settings
secure_error_handler = SecureErrorHandler(environment=settings.ENVIRONMENT)


def sanitize_for_logging(data: Any) -> Any:
    """
    Convenience function for sanitizing data before logging.
    
    Args:
        data: Data to sanitize
        
    Returns:
        Sanitized data safe for logging
    """
    if isinstance(data, dict):
        return secure_error_handler.sanitize_dict(data)
    elif isinstance(data, str):
        return secure_error_handler.sanitize_text(data)
    else:
        return secure_error_handler.sanitize_text(str(data))


def secure_log_error(message: str, context: Optional[Dict[str, Any]] = None) -> None:
    """
    Convenience function for secure error logging.
    
    Args:
        message: Error message to log
        context: Optional context dictionary
    """
    sanitized_message = secure_error_handler.sanitize_text(message)
    sanitized_context = secure_error_handler.sanitize_dict(context) if context else {}
    
    logger.error(f"{sanitized_message} | Context: {sanitized_context}")