"""
Additional error handling utilities for specific edge cases
Complements the centralized secure error handler with specialized utilities
"""

import functools
import asyncio
import logging
from typing import Any, Callable, Optional, Dict, Union, TypeVar, ParamSpec
from datetime import datetime

from app.core.secure_error_handler import secure_error_handler, secure_log_error, sanitize_for_logging

logger = logging.getLogger(__name__)

# Type hints for decorators
P = ParamSpec('P')
T = TypeVar('T')

class ErrorHandlingUtilities:
    """
    Additional error handling utilities for specific edge cases
    REFACTORING: Created to standardize error patterns across the application
    """
    
    @staticmethod
    def retry_with_exponential_backoff(
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        exceptions: tuple = (Exception,)
    ):
        """
        Decorator for retrying functions with exponential backoff
        Useful for external API calls and database operations
        """
        def decorator(func: Callable[P, T]) -> Callable[P, T]:
            @functools.wraps(func)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
                last_exception = None
                
                for attempt in range(max_retries + 1):
                    try:
                        if asyncio.iscoroutinefunction(func):
                            return await func(*args, **kwargs)
                        else:
                            return func(*args, **kwargs)
                            
                    except exceptions as e:
                        last_exception = e
                        
                        if attempt == max_retries:
                            secure_log_error(
                                f"Function {func.__name__} failed after {max_retries} retries",
                                {
                                    "function": func.__name__,
                                    "attempts": attempt + 1,
                                    "error": str(e),
                                    "operation": "retry_with_backoff"
                                }
                            )
                            raise e
                        
                        # Calculate delay with exponential backoff
                        delay = min(base_delay * (2 ** attempt), max_delay)
                        
                        secure_log_error(
                            f"Function {func.__name__} failed, retrying in {delay}s",
                            {
                                "function": func.__name__,
                                "attempt": attempt + 1,
                                "delay": delay,
                                "error": str(e),
                                "operation": "retry_attempt"
                            }
                        )
                        
                        await asyncio.sleep(delay)
                
                raise last_exception
            
            return wrapper
        return decorator
    
    @staticmethod
    def handle_database_errors(operation_name: str):
        """
        Decorator for handling database-specific errors
        Provides consistent error handling for database operations
        """
        def decorator(func: Callable[P, T]) -> Callable[P, T]:
            @functools.wraps(func)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
                try:
                    if asyncio.iscoroutinefunction(func):
                        return await func(*args, **kwargs)
                    else:
                        return func(*args, **kwargs)
                        
                except Exception as e:
                    error_type = type(e).__name__.lower()
                    
                    # Categorize database errors
                    if any(db_error in error_type for db_error in ['connection', 'timeout', 'pool']):
                        category = "database_connection"
                    elif any(db_error in error_type for db_error in ['integrity', 'constraint']):
                        category = "database_integrity"
                    elif any(db_error in error_type for db_error in ['syntax', 'sql']):
                        category = "database_query"
                    else:
                        category = "database_general"
                    
                    secure_log_error(
                        f"Database operation failed: {operation_name}",
                        {
                            "operation": operation_name,
                            "error_category": category,
                            "error_type": type(e).__name__,
                            "error": str(e)
                        }
                    )
                    
                    # Re-raise with appropriate category for the error handler
                    if hasattr(e, 'error_category'):
                        e.error_category = category
                    raise e
            
            return wrapper
        return decorator
    
    @staticmethod
    def handle_file_operations(operation_name: str):
        """
        Decorator for handling file operation errors
        Provides consistent error handling for file I/O operations
        """
        def decorator(func: Callable[P, T]) -> Callable[P, T]:
            @functools.wraps(func)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
                try:
                    if asyncio.iscoroutinefunction(func):
                        return await func(*args, **kwargs)
                    else:
                        return func(*args, **kwargs)
                        
                except FileNotFoundError as e:
                    secure_log_error(
                        f"File not found during {operation_name}",
                        {
                            "operation": operation_name,
                            "error_type": "file_not_found",
                            "error": str(e)
                        }
                    )
                    raise e
                    
                except PermissionError as e:
                    secure_log_error(
                        f"Permission denied during {operation_name}",
                        {
                            "operation": operation_name,
                            "error_type": "permission_denied",
                            "error": str(e)
                        }
                    )
                    raise e
                    
                except OSError as e:
                    secure_log_error(
                        f"OS error during {operation_name}",
                        {
                            "operation": operation_name,
                            "error_type": "os_error",
                            "error": str(e)
                        }
                    )
                    raise e
                    
                except Exception as e:
                    secure_log_error(
                        f"Unexpected error during file operation: {operation_name}",
                        {
                            "operation": operation_name,
                            "error_type": type(e).__name__,
                            "error": str(e)
                        }
                    )
                    raise e
            
            return wrapper
        return decorator
    
    @staticmethod
    def handle_api_calls(service_name: str, timeout_seconds: int = 30):
        """
        Decorator for handling external API call errors
        Provides consistent error handling for external service calls
        """
        def decorator(func: Callable[P, T]) -> Callable[P, T]:
            @functools.wraps(func)
            async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
                start_time = datetime.utcnow()
                
                try:
                    # Apply timeout if it's an async function
                    if asyncio.iscoroutinefunction(func):
                        result = await asyncio.wait_for(
                            func(*args, **kwargs),
                            timeout=timeout_seconds
                        )
                    else:
                        result = func(*args, **kwargs)
                    
                    # Log successful API call
                    duration = (datetime.utcnow() - start_time).total_seconds()
                    secure_log_error(
                        f"API call successful: {service_name}",
                        {
                            "service": service_name,
                            "duration_seconds": duration,
                            "status": "success"
                        }
                    )
                    
                    return result
                    
                except asyncio.TimeoutError as e:
                    duration = (datetime.utcnow() - start_time).total_seconds()
                    secure_log_error(
                        f"API call timeout: {service_name}",
                        {
                            "service": service_name,
                            "timeout_seconds": timeout_seconds,
                            "duration_seconds": duration,
                            "error_type": "timeout"
                        }
                    )
                    raise e
                    
                except Exception as e:
                    duration = (datetime.utcnow() - start_time).total_seconds()
                    error_type = type(e).__name__.lower()
                    
                    # Categorize API errors
                    if "connection" in error_type or "network" in error_type:
                        category = "api_connection"
                    elif "auth" in error_type or "401" in str(e):
                        category = "api_authentication"
                    elif "rate" in error_type or "429" in str(e):
                        category = "api_rate_limit"
                    elif any(status in str(e) for status in ["400", "404", "422"]):
                        category = "api_client_error"
                    elif any(status in str(e) for status in ["500", "502", "503"]):
                        category = "api_server_error"
                    else:
                        category = "api_general"
                    
                    secure_log_error(
                        f"API call failed: {service_name}",
                        {
                            "service": service_name,
                            "error_category": category,
                            "error_type": type(e).__name__,
                            "duration_seconds": duration,
                            "error": str(e)
                        }
                    )
                    
                    raise e
            
            return wrapper
        return decorator
    
    @staticmethod
    def safe_execute(
        operation: Callable[[], T],
        fallback_value: Optional[T] = None,
        operation_name: str = "unknown_operation",
        suppress_exceptions: bool = False
    ) -> Optional[T]:
        """
        Safely execute an operation with optional fallback
        Useful for non-critical operations that shouldn't break the main flow
        """
        try:
            return operation()
        except Exception as e:
            secure_log_error(
                f"Safe execution failed: {operation_name}",
                {
                    "operation": operation_name,
                    "error_type": type(e).__name__,
                    "error": str(e),
                    "fallback_used": fallback_value is not None,
                    "suppress_exceptions": suppress_exceptions
                }
            )
            
            if not suppress_exceptions:
                raise e
            
            return fallback_value

    @staticmethod
    def validate_and_sanitize_input(
        data: Any,
        validation_rules: Optional[Dict[str, Any]] = None,
        operation_name: str = "input_validation"
    ) -> Any:
        """
        Validate and sanitize input data
        Provides consistent input validation across the application
        """
        try:
            # Basic sanitization
            if isinstance(data, str):
                sanitized_data = sanitize_for_logging(data)
            elif isinstance(data, dict):
                sanitized_data = secure_error_handler.sanitize_dict(data)
            else:
                sanitized_data = data
            
            # Apply validation rules if provided
            if validation_rules:
                for rule_name, rule_value in validation_rules.items():
                    if rule_name == "max_length" and isinstance(sanitized_data, str):
                        if len(sanitized_data) > rule_value:
                            raise ValueError(f"Input exceeds maximum length of {rule_value}")
                    elif rule_name == "required_fields" and isinstance(sanitized_data, dict):
                        for field in rule_value:
                            if field not in sanitized_data:
                                raise ValueError(f"Required field '{field}' is missing")
            
            return sanitized_data
            
        except Exception as e:
            secure_log_error(
                f"Input validation failed: {operation_name}",
                {
                    "operation": operation_name,
                    "error_type": type(e).__name__,
                    "error": str(e),
                    "validation_rules": validation_rules
                }
            )
            raise e


# Convenience instances and functions
error_utils = ErrorHandlingUtilities()

# Common decorators
retry_api_call = error_utils.retry_with_exponential_backoff(max_retries=3, base_delay=1.0)
handle_db_operation = error_utils.handle_database_errors
handle_file_operation = error_utils.handle_file_operations
handle_external_api = error_utils.handle_api_calls

# Common validation functions
def validate_file_upload(file_data: Dict[str, Any]) -> Dict[str, Any]:
    """Validate file upload data"""
    return error_utils.validate_and_sanitize_input(
        file_data,
        validation_rules={
            "required_fields": ["filename", "content_type", "size"],
            "max_length": 10 * 1024 * 1024  # 10MB
        },
        operation_name="file_upload_validation"
    )

def validate_query_input(query_data: Dict[str, Any]) -> Dict[str, Any]:
    """Validate query input data"""
    return error_utils.validate_and_sanitize_input(
        query_data,
        validation_rules={
            "required_fields": ["query"],
            "max_length": 10000  # 10k characters
        },
        operation_name="query_validation"
    )