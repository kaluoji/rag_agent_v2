"""
Secure HTTP client service for external API integrations.
Provides circuit breaker, retries, TLS verification, and comprehensive security features.
Integrates with existing audit and rate limiting systems.
"""

import asyncio
import logging
import time
import json
from typing import Dict, Any, Optional, Union, List, Callable
from datetime import datetime, timedelta
from enum import Enum
import hashlib
import ssl
from urllib.parse import urlparse
import httpx
from tenacity import (
    retry, 
    stop_after_attempt, 
    wait_exponential, 
    retry_if_exception_type,
    RetryError
)

from app.core.config import settings
from app.core.secrets_manager import secure_settings

logger = logging.getLogger(__name__)


class CircuitBreakerState(Enum):
    """Circuit breaker states"""
    CLOSED = "closed"        # Normal operation
    OPEN = "open"           # Failing, reject requests
    HALF_OPEN = "half_open" # Testing recovery


class APIRateLimitExceeded(Exception):
    """Raised when API rate limit is exceeded"""
    pass


class APISecurityError(Exception):
    """Raised for security-related API errors"""
    pass


class CircuitBreakerOpen(Exception):
    """Raised when circuit breaker is open"""
    pass


class CircuitBreaker:
    """Circuit breaker implementation for external API calls"""
    
    def __init__(
        self, 
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        expected_exception: type = httpx.HTTPError
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception
        
        self.state = CircuitBreakerState.CLOSED
        self.failure_count = 0
        self.last_failure_time = None
        self.next_attempt_time = None
    
    def call(self, func: Callable, *args, **kwargs):
        """Execute function with circuit breaker protection"""
        if self.state == CircuitBreakerState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitBreakerState.HALF_OPEN
                logger.info("Circuit breaker moved to HALF_OPEN state")
            else:
                raise CircuitBreakerOpen(
                    f"Circuit breaker is OPEN. Next attempt at {self.next_attempt_time}"
                )
        
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except self.expected_exception as e:
            self._on_failure()
            raise
    
    def _should_attempt_reset(self) -> bool:
        """Check if we should attempt to reset the circuit breaker"""
        return (
            self.next_attempt_time is not None and
            time.time() >= self.next_attempt_time
        )
    
    def _on_success(self):
        """Handle successful call"""
        self.failure_count = 0
        self.state = CircuitBreakerState.CLOSED
    
    def _on_failure(self):
        """Handle failed call"""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitBreakerState.OPEN
            self.next_attempt_time = time.time() + self.recovery_timeout
            logger.warning(
                f"Circuit breaker opened after {self.failure_count} failures. "
                f"Will retry at {datetime.fromtimestamp(self.next_attempt_time)}"
            )


class SecureHTTPClient:
    """
    Secure HTTP client with comprehensive security features.
    Integrates with existing authentication and logging systems.
    """
    
    def __init__(self, service_name: str = "default"):
        self.service_name = service_name
        self.circuit_breakers: Dict[str, CircuitBreaker] = {}
        self.rate_limiters: Dict[str, Dict] = {}
        
        # Security configurations
        self.trusted_cas = []  # Additional trusted CAs if needed
        self.blocked_hosts = set()  # Blocked hosts for security
        self.allowed_hosts = set()  # Allowed hosts (whitelist mode)
        
        # Request tracking for auditing
        self.request_log = []
        self.max_log_size = 1000
        
        # Default client settings
        self.default_timeout = httpx.Timeout(30.0, connect=10.0)
        self.default_limits = httpx.Limits(
            max_keepalive_connections=20,
            max_connections=100
        )
    
    def _create_client(self, **kwargs) -> httpx.AsyncClient:
        """Create configured HTTP client with security settings"""
        # SSL/TLS configuration
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = True
        ssl_context.verify_mode = ssl.CERT_REQUIRED
        
        # Security headers
        default_headers = {
            'User-Agent': f'RAG-Agent-API/{settings.VERSION} (Secure Client)',
            'Accept': 'application/json',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'DNT': '1'  # Do Not Track
        }
        
        # Merge with provided headers
        headers = {**default_headers, **kwargs.pop('headers', {})}
        
        client_config = {
            'timeout': kwargs.pop('timeout', self.default_timeout),
            'limits': kwargs.pop('limits', self.default_limits),
            'headers': headers,
            'follow_redirects': kwargs.pop('follow_redirects', True),
            'max_redirects': kwargs.pop('max_redirects', 3),
            'verify': ssl_context,
            **kwargs
        }
        
        return httpx.AsyncClient(**client_config)
    
    def _get_circuit_breaker(self, host: str) -> CircuitBreaker:
        """Get or create circuit breaker for host"""
        if host not in self.circuit_breakers:
            self.circuit_breakers[host] = CircuitBreaker()
        return self.circuit_breakers[host]
    
    def _validate_request(self, url: str, method: str) -> None:
        """Validate request for security"""
        parsed_url = urlparse(url)
        host = parsed_url.hostname
        
        # Check blocked hosts
        if host in self.blocked_hosts:
            raise APISecurityError(f"Host {host} is blocked")
        
        # Check allowed hosts (if whitelist mode enabled)
        if self.allowed_hosts and host not in self.allowed_hosts:
            raise APISecurityError(f"Host {host} not in allowed list")
        
        # Validate scheme
        if parsed_url.scheme not in ['https', 'http']:
            raise APISecurityError(f"Unsupported scheme: {parsed_url.scheme}")
        
        # Force HTTPS in production
        if settings.is_production() and parsed_url.scheme != 'https':
            raise APISecurityError("HTTPS required in production")
    
    def _check_rate_limit(self, host: str) -> None:
        """Check rate limit for host"""
        if host not in self.rate_limiters:
            self.rate_limiters[host] = {
                'requests': [],
                'limit': 100,  # requests per minute
                'window': 60   # seconds
            }
        
        rate_limiter = self.rate_limiters[host]
        now = time.time()
        window_start = now - rate_limiter['window']
        
        # Clean old requests
        rate_limiter['requests'] = [
            req_time for req_time in rate_limiter['requests']
            if req_time > window_start
        ]
        
        # Check limit
        if len(rate_limiter['requests']) >= rate_limiter['limit']:
            raise APIRateLimitExceeded(
                f"Rate limit exceeded for {host}: "
                f"{rate_limiter['limit']} requests per {rate_limiter['window']} seconds"
            )
        
        # Add current request
        rate_limiter['requests'].append(now)
    
    def _log_request(self, method: str, url: str, status_code: Optional[int] = None, 
                    error: Optional[str] = None, duration: Optional[float] = None):
        """Log request for auditing"""
        log_entry = {
            'timestamp': datetime.utcnow().isoformat(),
            'service': self.service_name,
            'method': method,
            'url': url,
            'status_code': status_code,
            'error': error,
            'duration_ms': int(duration * 1000) if duration else None
        }
        
        self.request_log.append(log_entry)
        
        # Trim log if needed
        if len(self.request_log) > self.max_log_size:
            self.request_log = self.request_log[-self.max_log_size//2:]
        
        # Log to application logger
        if error:
            logger.error(f"HTTP {method} {url} failed: {error}")
        elif status_code and status_code >= 400:
            logger.warning(f"HTTP {method} {url} returned {status_code}")
        else:
            logger.info(f"HTTP {method} {url} completed successfully")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError))
    )
    async def _make_request(
        self, 
        method: str, 
        url: str, 
        **kwargs
    ) -> httpx.Response:
        """Make HTTP request with retries and security checks"""
        parsed_url = urlparse(url)
        host = parsed_url.hostname
        
        # Validate request
        self._validate_request(url, method)
        
        # Check rate limit
        self._check_rate_limit(host)
        
        # Get circuit breaker
        circuit_breaker = self._get_circuit_breaker(host)
        
        start_time = time.time()
        
        async def make_call():
            async with self._create_client() as client:
                return await client.request(method, url, **kwargs)
        
        try:
            response = circuit_breaker.call(await make_call)
            duration = time.time() - start_time
            
            # Log successful request
            self._log_request(method, url, response.status_code, None, duration)
            
            # Check for client/server errors
            if response.status_code >= 400:
                logger.warning(f"HTTP {response.status_code} from {url}")
            
            return response
            
        except Exception as e:
            duration = time.time() - start_time
            error_msg = str(e)
            
            # Log failed request
            self._log_request(method, url, None, error_msg, duration)
            
            # Re-raise with context
            if isinstance(e, CircuitBreakerOpen):
                raise APISecurityError(f"Service {host} unavailable: {error_msg}")
            
            raise
    
    async def get(self, url: str, **kwargs) -> httpx.Response:
        """Secure GET request"""
        return await self._make_request('GET', url, **kwargs)
    
    async def post(self, url: str, **kwargs) -> httpx.Response:
        """Secure POST request"""
        return await self._make_request('POST', url, **kwargs)
    
    async def put(self, url: str, **kwargs) -> httpx.Response:
        """Secure PUT request"""
        return await self._make_request('PUT', url, **kwargs)
    
    async def delete(self, url: str, **kwargs) -> httpx.Response:
        """Secure DELETE request"""
        return await self._make_request('DELETE', url, **kwargs)
    
    async def patch(self, url: str, **kwargs) -> httpx.Response:
        """Secure PATCH request"""
        return await self._make_request('PATCH', url, **kwargs)
    
    def configure_rate_limit(self, host: str, limit: int, window: int = 60):
        """Configure rate limit for specific host"""
        self.rate_limiters[host] = {
            'requests': [],
            'limit': limit,
            'window': window
        }
        logger.info(f"Configured rate limit for {host}: {limit} requests per {window}s")
    
    def block_host(self, host: str):
        """Block a host for security"""
        self.blocked_hosts.add(host)
        logger.warning(f"Host {host} blocked")
    
    def allow_host(self, host: str):
        """Add host to allowed list"""
        self.allowed_hosts.add(host)
        logger.info(f"Host {host} added to allowed list")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get client statistics"""
        stats = {
            'service_name': self.service_name,
            'circuit_breakers': {
                host: {
                    'state': cb.state.value,
                    'failure_count': cb.failure_count,
                    'last_failure': cb.last_failure_time
                }
                for host, cb in self.circuit_breakers.items()
            },
            'rate_limiters': {
                host: {
                    'current_requests': len(rl['requests']),
                    'limit': rl['limit'],
                    'window': rl['window']
                }
                for host, rl in self.rate_limiters.items()
            },
            'blocked_hosts': list(self.blocked_hosts),
            'allowed_hosts': list(self.allowed_hosts),
            'total_requests': len(self.request_log)
        }
        return stats
    
    def get_request_log(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recent request log"""
        return self.request_log[-limit:]


# Pre-configured clients for different services
class ExternalAPIClients:
    """Factory for service-specific HTTP clients"""
    
    _clients: Dict[str, SecureHTTPClient] = {}
    
    @classmethod
    def get_openai_client(cls) -> SecureHTTPClient:
        """Get OpenAI API client"""
        if 'openai' not in cls._clients:
            client = SecureHTTPClient('openai')
            client.configure_rate_limit('api.openai.com', 60, 60)  # 60 requests per minute
            client.allow_host('api.openai.com')
            cls._clients['openai'] = client
        return cls._clients['openai']
    
    @classmethod
    def get_supabase_client(cls) -> SecureHTTPClient:
        """Get Supabase API client"""
        if 'supabase' not in cls._clients:
            client = SecureHTTPClient('supabase')
            # Configure based on your Supabase URL
            if hasattr(settings, 'supabase_url'):
                parsed = urlparse(settings.supabase_url)
                if parsed.hostname:
                    client.allow_host(parsed.hostname)
                    client.configure_rate_limit(parsed.hostname, 100, 60)
            cls._clients['supabase'] = client
        return cls._clients['supabase']
    
    @classmethod
    def get_generic_client(cls, service_name: str) -> SecureHTTPClient:
        """Get generic secure client"""
        if service_name not in cls._clients:
            cls._clients[service_name] = SecureHTTPClient(service_name)
        return cls._clients[service_name]
    
    @classmethod
    def get_all_stats(cls) -> Dict[str, Dict[str, Any]]:
        """Get stats for all clients"""
        return {name: client.get_stats() for name, client in cls._clients.items()}


# Global instances for easy access
openai_client = ExternalAPIClients.get_openai_client()
supabase_client = ExternalAPIClients.get_supabase_client()

# Convenience function
def get_secure_client(service_name: str = "default") -> SecureHTTPClient:
    """Get a secure HTTP client instance"""
    return ExternalAPIClients.get_generic_client(service_name)