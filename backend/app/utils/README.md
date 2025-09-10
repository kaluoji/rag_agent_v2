# Error Handling Utilities Documentation

## **Overview**

This module provides advanced error handling utilities that complement the centralized secure error handler. These utilities implement common patterns like retry logic, error categorization, and safe execution for improved application reliability and maintainability.

## **Available Utilities**

### **1. ErrorHandlingUtilities Class**

Main class containing all error handling decorators and utilities.

```python
from app.utils.error_handling import ErrorHandlingUtilities

error_handler = ErrorHandlingUtilities()
```

### **2. Retry with Exponential Backoff**

Automatically retries failed operations with exponential backoff.

**Usage:**
```python
from app.utils.error_handling import retry_api_call

@retry_api_call
async def call_external_service():
    # This will retry up to 3 times with exponential backoff
    response = await external_api.get_data()
    return response

# Custom retry configuration
@error_utils.retry_with_exponential_backoff(
    max_retries=5,
    base_delay=2.0,
    max_delay=120.0,
    exceptions=(ConnectionError, TimeoutError)
)
async def critical_operation():
    # Custom retry behavior
    pass
```

**Parameters:**
- `max_retries: int = 3` - Maximum number of retry attempts
- `base_delay: float = 1.0` - Initial delay in seconds
- `max_delay: float = 60.0` - Maximum delay between retries
- `exceptions: tuple = (Exception,)` - Exception types to retry on

**Features:**
- Exponential backoff: delay = base_delay * (2 ^ attempt)
- Maximum delay cap to prevent excessive waiting
- Secure logging of retry attempts and failures
- Works with both sync and async functions

### **3. Database Error Handler**

Categorizes and handles database-specific errors consistently.

**Usage:**
```python
from app.utils.error_handling import handle_db_operation

@handle_db_operation("user_creation")
async def create_user(user_data):
    # Database operation that will have consistent error handling
    user = await db.users.create(user_data)
    return user
```

**Error Categories:**
- `database_connection` - Connection, timeout, pool errors
- `database_integrity` - Constraint, integrity violations
- `database_query` - SQL syntax, query errors
- `database_general` - Other database-related errors

### **4. File Operation Handler**

Handles file I/O operations with appropriate error categorization.

**Usage:**
```python
from app.utils.error_handling import handle_file_operation

@handle_file_operation("document_processing")
async def process_document(file_path):
    # File operations with consistent error handling
    with open(file_path, 'r') as f:
        content = f.read()
    return process_content(content)
```

**Handled Exceptions:**
- `FileNotFoundError` - Missing files
- `PermissionError` - Access denied
- `OSError` - General OS-level file errors

### **5. External API Call Handler**

Manages external service calls with timeout and error categorization.

**Usage:**
```python
from app.utils.error_handling import handle_external_api

@handle_external_api("openai_service", timeout_seconds=30)
async def call_openai_api():
    # API call with automatic timeout and error handling
    response = await openai_client.completions.create(...)
    return response
```

**Error Categories:**
- `api_connection` - Network, connection errors
- `api_authentication` - Auth failures (401)
- `api_rate_limit` - Rate limiting (429)
- `api_client_error` - Client errors (400, 404, 422)
- `api_server_error` - Server errors (500, 502, 503)
- `api_general` - Other API-related errors

**Features:**
- Automatic timeout handling
- Performance timing measurement
- Success/failure logging with metrics
- Error categorization for appropriate responses

### **6. Safe Execution Utility**

Safely execute operations with fallback values for non-critical code.

**Usage:**
```python
from app.utils.error_handling import error_utils

# With fallback value
result = error_utils.safe_execute(
    lambda: risky_operation(),
    fallback_value="default_value",
    operation_name="non_critical_feature",
    suppress_exceptions=True
)

# Without exception suppression (will re-raise)
result = error_utils.safe_execute(
    lambda: critical_operation(),
    operation_name="critical_feature",
    suppress_exceptions=False
)
```

**Parameters:**
- `operation: Callable` - The operation to execute safely
- `fallback_value: Any = None` - Value to return on failure
- `operation_name: str` - Name for logging purposes
- `suppress_exceptions: bool = False` - Whether to suppress exceptions

**Use Cases:**
- Non-critical features that shouldn't break main flow
- Optional data enrichment
- Graceful degradation scenarios

### **7. Input Validation and Sanitization**

Validates and sanitizes input data with configurable rules.

**Usage:**
```python
from app.utils.error_handling import validate_file_upload, validate_query_input

# File upload validation
file_data = validate_file_upload({
    "filename": "document.pdf",
    "content_type": "application/pdf",
    "size": 1024
})

# Query validation
query_data = validate_query_input({
    "query": "What is compliance?",
    "context": "regulatory"
})

# Custom validation
clean_data = error_utils.validate_and_sanitize_input(
    user_input,
    validation_rules={
        "max_length": 1000,
        "required_fields": ["name", "email"]
    },
    operation_name="user_registration"
)
```

**Validation Rules:**
- `max_length: int` - Maximum string length
- `required_fields: List[str]` - Required dictionary fields
- Custom rules can be added as needed

**Features:**
- Automatic sensitive data sanitization
- Configurable validation rules
- Consistent error messages
- Security-first approach

## **Convenience Functions and Decorators**

### **Pre-configured Decorators:**
```python
from app.utils.error_handling import (
    retry_api_call,           # 3 retries, 1s base delay
    handle_db_operation,      # Database error categorization
    handle_file_operation,    # File I/O error handling
    handle_external_api       # API call management
)
```

### **Validation Functions:**
```python
from app.utils.error_handling import (
    validate_file_upload,     # File upload data validation
    validate_query_input      # Query input validation
)
```

## **Integration Examples**

### **Service Class Integration:**
```python
from app.utils.error_handling import handle_db_operation, retry_api_call
from app.core.secure_error_handler import secure_log_error

class UserService:
    @handle_db_operation("get_user")
    async def get_user(self, user_id: str):
        return await self.db.users.find_one({"id": user_id})
    
    @retry_api_call
    @handle_external_api("notification_service")
    async def send_notification(self, user_id: str, message: str):
        return await self.notification_client.send(user_id, message)
    
    @handle_file_operation("avatar_upload")
    async def save_avatar(self, user_id: str, file_data: bytes):
        file_path = f"/uploads/{user_id}/avatar.jpg"
        with open(file_path, "wb") as f:
            f.write(file_data)
        return file_path
```

### **FastAPI Endpoint Integration:**
```python
from fastapi import APIRouter, HTTPException, Request
from app.utils.error_handling import validate_query_input, handle_external_api

@router.post("/process-query")
async def process_query(query_data: dict, request: Request):
    try:
        # Validate and sanitize input
        clean_query = validate_query_input(query_data)
        
        # Process with error handling
        result = await process_with_ai(clean_query["query"])
        
        return {"response": result}
    
    except Exception as e:
        # Use centralized error handler
        request_id = secure_error_handler.log_error_securely(e, request)
        error_response, status_code = secure_error_handler.create_error_response(e, request_id)
        raise HTTPException(status_code=status_code, detail=error_response["message"])

@handle_external_api("ai_service", timeout_seconds=60)
async def process_with_ai(query: str):
    # AI processing with timeout and error categorization
    return await ai_client.process(query)
```

## **Best Practices**

### **1. Decorator Order:**
Apply decorators in the correct order (outer to inner):
```python
@retry_api_call                    # Outermost: retry the whole operation
@handle_external_api("service")    # Middle: handle API-specific errors  
@handle_db_operation("operation")  # Inner: handle operation-specific errors
async def complex_operation():
    pass
```

### **2. Error Context:**
Always provide meaningful operation names:
```python
@handle_db_operation("user_profile_update")  # Specific operation
async def update_profile(user_id, data):
    # Better than generic "database_operation"
    pass
```

### **3. Timeout Configuration:**
Set appropriate timeouts for different services:
```python
@handle_external_api("fast_service", timeout_seconds=5)    # Quick API
@handle_external_api("ai_service", timeout_seconds=60)     # AI processing
@handle_external_api("report_service", timeout_seconds=300) # Report generation
```

### **4. Safe Execution for Optional Features:**
```python
# User analytics (optional feature)
analytics_data = error_utils.safe_execute(
    lambda: collect_user_analytics(user_id),
    fallback_value={},
    operation_name="user_analytics",
    suppress_exceptions=True
)

# Don't let analytics failure break user creation
user = await create_user(user_data)
user.analytics = analytics_data
```

## **Performance Considerations**

### **1. Retry Strategy:**
- Use appropriate retry limits to avoid cascading failures
- Set reasonable max_delay to prevent excessive waiting
- Consider circuit breaker pattern for critical services

### **2. Logging Performance:**
- Error handlers use async logging where possible
- Sanitization is optimized for common patterns
- Development vs production logging levels

### **3. Memory Usage:**
- Decorators maintain minimal state
- Exception handling doesn't retain large objects
- Cleanup is automatic after error processing

## **Security Features**

### **1. Data Sanitization:**
All error handling utilities automatically sanitize sensitive data before logging:
- API keys and tokens
- Database connection strings
- User passwords and secrets
- File paths and internal system info

### **2. Information Disclosure Prevention:**
- Production environments get generic error messages
- Detailed errors only in development
- Request IDs for secure error tracking

### **3. Input Validation:**
- Automatic XSS prevention through sanitization
- SQL injection prevention through parameter validation
- File upload security through type and size validation

## **Testing**

Comprehensive tests are available in `tests/test_error_handling_utils.py`:

```python
pytest backend/tests/test_error_handling_utils.py -v
```

**Test Coverage:**
- All decorator combinations
- Edge cases and error scenarios
- Performance characteristics
- Security sanitization
- Integration scenarios

## **Monitoring and Observability**

### **Metrics Collected:**
- Error rates by category and service
- Retry success/failure rates
- API response times and success rates
- File operation performance

### **Log Structure:**
All errors are logged with consistent structure:
```json
{
  "timestamp": "2024-01-01T12:00:00Z",
  "operation": "user_creation",
  "error_category": "database_integrity",
  "error_type": "IntegrityError",
  "request_id": "req_12345",
  "context": {...}
}
```

## **Future Enhancements**

Planned improvements:

1. **Circuit Breaker Pattern:** Automatic service degradation
2. **Metrics Integration:** Prometheus/Grafana integration
3. **Alerting:** Automatic error threshold alerts
4. **Rate Limiting:** Built-in rate limiting decorators
5. **Tracing:** Distributed tracing support