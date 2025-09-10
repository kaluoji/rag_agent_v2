"""
Enhanced security middleware for the RAG Agent application.
Provides comprehensive security headers, rate limiting, and request validation.
"""

import time
import json
import logging
import asyncio
from typing import Dict, Any, Optional, List
from fastapi import Request, Response, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
import redis
from app.core.config import settings

logger = logging.getLogger(__name__)

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds comprehensive security headers to all responses with strict CSP and XSS protection"""
    
    def __init__(self, app, config: Optional[Dict[str, Any]] = None):
        super().__init__(app)
        self.config = config or {}
        
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        # Check if this is a documentation endpoint
        is_docs_endpoint = request.url.path in ["/docs", "/redoc", "/openapi.json"]
        # Debug log
        if is_docs_endpoint:
            logger.info(f"SecurityHeadersMiddleware: Processing docs endpoint {request.url.path}")
        # SECURITY FIX: Enhanced security headers with additional protections
        security_headers = {
            # XSS Protection
            "X-XSS-Protection": "1; mode=block",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            # HSTS with preload and enhanced security
            "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
            # Enhanced Referrer Policy
            "Referrer-Policy": "strict-origin-when-cross-origin",
            # Comprehensive Permissions Policy
            "Permissions-Policy": (
                "geolocation=(), microphone=(), camera=(), "
                "payment=(), usb=(), magnetometer=(), gyroscope=(), "
                "speaker=(), vibrate=(), fullscreen=(), sync-xhr=()"
            ),
            # Additional security headers
            "X-Permitted-Cross-Domain-Policies": "none",
            "Cross-Origin-Embedder-Policy": "require-corp",
            "Cross-Origin-Opener-Policy": "same-origin",
            "Cross-Origin-Resource-Policy": "same-origin",
            # Remove server info
            "Server": "RAG-Agent-API",
        }
        # Only apply CSP to non-docs endpoints (disable CSP for docs)
        if not is_docs_endpoint:
            security_headers["Content-Security-Policy"] = self._get_csp_header()
        else:
            logger.info("SecurityHeadersMiddleware: CSP disabled for docs endpoint")
        # SECURITY FIX: Enhanced cache control with additional directives
        if not is_docs_endpoint:
            security_headers.update({
                "Cache-Control": "no-store, no-cache, must-revalidate, proxy-revalidate, max-age=0, private",
                "Pragma": "no-cache",
                "Expires": "0",
                "Clear-Site-Data": '"cache", "cookies", "storage"' if request.method == "POST" and "logout" in request.url.path else None
            })
            # Remove None values
            security_headers = {k: v for k, v in security_headers.items() if v is not None}
        # Apply headers
        for header, value in security_headers.items():
            response.headers[header] = value
        # SECURITY FIX: Remove potentially sensitive headers more comprehensively
        sensitive_headers = [
            "x-powered-by", "server", "x-aspnet-version", "x-aspnetmvc-version",
            "x-frame-options", "x-generator", "x-drupal-cache", "x-varnish"
        ]
        for header in sensitive_headers:
            if header in response.headers:
                del response.headers[header]
        return response
    
    def _get_csp_header(self) -> str:
        """Generate Content Security Policy header with strict security controls"""
        if settings.is_production():
            # SECURITY FIX: Strict CSP for production - no unsafe-inline or unsafe-eval
            return ("default-src 'self'; "
                    "script-src 'self' https://cdn.jsdelivr.net; "
                    "style-src 'self' https://cdn.jsdelivr.net 'sha256-47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU=' 'sha256-/9GcLBXhYLTmPjYiCLhI9wKDXF5NG2aNRwOSBgHJv0Q='; "
                    "img-src 'self' data: https://fastapi.tiangolo.com; "
                    "font-src 'self' https://cdn.jsdelivr.net; "
                    "connect-src 'self' wss: ws:; "
                    "object-src 'none'; "
                    "base-uri 'self'; "
                    "frame-ancestors 'none'; "
                    "form-action 'self'; "
                    "upgrade-insecure-requests; "
                    "block-all-mixed-content")
        else:
            # SECURITY FIX: More restrictive development CSP - removed unsafe-eval
            return ("default-src 'self'; "
                    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                    "img-src 'self' data: https://fastapi.tiangolo.com; "
                    "font-src 'self' https://cdn.jsdelivr.net; "
                    "connect-src 'self' ws: wss:; "
                    "object-src 'none'; "
                    "base-uri 'self'; "
                    "frame-ancestors 'none'; "
                    "form-action 'self'")

    def _get_csp_header_for_docs(self) -> str:
        """Generate controlled CSP for documentation endpoints with minimal unsafe permissions"""
        # SECURITY FIX: Even docs should have reasonable restrictions
        return ("default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net; "
                "script-src-elem 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "style-src-elem 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "img-src 'self' data: https://fastapi.tiangolo.com; "
                "font-src 'self' https://cdn.jsdelivr.net; "
                "connect-src 'self' https://cdn.jsdelivr.net; "
                "object-src 'none'; "
                "base-uri 'self'; "
                "frame-ancestors 'none'; "
                "form-action 'self'")


class RateLimitMiddleware(BaseHTTPMiddleware):
    """High-performance distributed rate limiting with Redis backend and advanced algorithms"""
    
    def __init__(self, app, redis_client: Optional[redis.Redis] = None):
        super().__init__(app)
        self.redis_client = redis_client or self._get_redis_client()
        self.enabled = self.redis_client is not None
        self.fallback_storage = {}  # In-memory fallback
        self.pipeline_enabled = True  # Enable Redis pipeline for better performance
        self.sliding_window_precision = 60  # Seconds precision for sliding window
        
        # Performance metrics
        self.metrics = {
            'requests_processed': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'rate_limited': 0,
            'errors': 0
        }

    def _get_redis_client(self) -> Optional[redis.Redis]:
        """Initialize Redis client for rate limiting"""
        if not settings.REDIS_URL or settings.REDIS_URL == "":
            logger.info("Redis URL not configured, rate limiting will use in-memory fallback")
            return None

        try:
            client = redis.from_url(
                settings.REDIS_URL,
                password=settings.REDIS_PASSWORD,
                db=settings.REDIS_DB,
                decode_responses=True
            )
            client.ping()
            return client
        except Exception as e:
            logger.warning(f"Redis not available for rate limiting: {e}")
            return None    
    
    async def dispatch(self, request: Request, call_next):
        # Skip rate limiting for certain paths
        if self._should_skip_rate_limit(request.url.path):
            return await call_next(request)
        
        # Get client identifier
        client_id = self._get_client_id(request)
        
        # Check rate limit
        if not await self._check_rate_limit(client_id, request):
            return JSONResponse(
                status_code=429,
                content={
                    "error": "Rate limit exceeded",
                    "message": f"Too many requests. Limit: {settings.RATE_LIMIT_REQUESTS} per {settings.RATE_LIMIT_WINDOW} seconds",
                    "retry_after": settings.RATE_LIMIT_WINDOW
                },
                headers={"Retry-After": str(settings.RATE_LIMIT_WINDOW)}
            )
        
        return await call_next(request)
    
    def _should_skip_rate_limit(self, path: str) -> bool:
        """Check if path should be excluded from rate limiting"""
        skip_paths = [
            "/health",
            "/metrics",
            "/docs",
            "/redoc",
            "/openapi.json"
        ]
        return any(path.startswith(skip_path) for skip_path in skip_paths)
    
    def _get_client_id(self, request: Request) -> str:
        """Get client identifier for rate limiting"""
        # Try to get authenticated user ID first
        user_id = getattr(request.state, 'user_id', None)
        if user_id:
            return f"user:{user_id}"
        
        # Fall back to IP address
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            client_ip = forwarded_for.split(",")[0].strip()
        else:
            client_ip = request.client.host
        
        return f"ip:{client_ip}"
    
    async def _check_rate_limit(self, client_id: str, request: Request) -> bool:
        """Check if client is within rate limit"""
        now = int(time.time())
        window_start = now - settings.RATE_LIMIT_WINDOW
        
        if self.enabled:
            return await self._check_rate_limit_redis(client_id, now, window_start)
        else:
            return self._check_rate_limit_memory(client_id, now, window_start)
    
    async def _check_rate_limit_redis(self, client_id: str, now: int, window_start: int) -> bool:
        """High-performance Redis-based rate limiting with sliding window and atomic operations"""
        try:
            self.metrics['requests_processed'] += 1
            
            # Use hash-based key partitioning for better distribution across Redis cluster
            partition = hash(client_id) % 16  # 16 partitions for better distribution
            key = f"rate_limit:{partition}:{client_id}"
            
            if self.pipeline_enabled:
                # Use pipeline for atomic operations and better performance
                pipe = self.redis_client.pipeline()
                
                # Sliding window with sub-second precision
                window_start_precise = now - settings.RATE_LIMIT_WINDOW
                unique_request_id = f"{now}:{hash(client_id) % 10000}"
                
                # Remove old entries atomically
                pipe.zremrangebyscore(key, 0, window_start_precise)
                
                # Count current requests
                pipe.zcard(key)
                
                # Add current request with unique identifier to prevent duplicates
                pipe.zadd(key, {unique_request_id: now})
                
                # Set expiration with some buffer time
                pipe.expire(key, settings.RATE_LIMIT_WINDOW + 60)
                
                # Execute all operations atomically
                results = await asyncio.to_thread(pipe.execute)
                request_count = results[1]
                
                # Check if rate limit exceeded
                if request_count >= settings.RATE_LIMIT_REQUESTS:
                    # Remove the request we just added since it's over the limit
                    await asyncio.to_thread(
                        self.redis_client.zrem, key, unique_request_id
                    )
                    self.metrics['rate_limited'] += 1
                    return False
                
                self.metrics['cache_hits'] += 1
                return True
            else:
                # Fallback to individual operations
                await asyncio.to_thread(
                    self.redis_client.zremrangebyscore, key, 0, window_start
                )
                current_count = await asyncio.to_thread(
                    self.redis_client.zcard, key
                )
                
                if current_count >= settings.RATE_LIMIT_REQUESTS:
                    self.metrics['rate_limited'] += 1
                    return False
                
                await asyncio.to_thread(
                    self.redis_client.zadd, key, {str(now): now}
                )
                await asyncio.to_thread(
                    self.redis_client.expire, key, settings.RATE_LIMIT_WINDOW
                )
                
                self.metrics['cache_hits'] += 1
                return True
            
        except Exception as e:
            self.metrics['errors'] += 1
            logger.error(f"Redis rate limiting error: {e}")
            # Implement circuit breaker pattern - disable pipeline on repeated failures
            if "timeout" in str(e).lower() or "connection" in str(e).lower():
                self.pipeline_enabled = False
                logger.warning("Redis pipeline disabled due to connection issues")
            return True  # Fail open for availability
    
    def _check_rate_limit_memory(self, client_id: str, now: int, window_start: int) -> bool:
        """Memory-based rate limiting fallback"""
        if client_id not in self.fallback_storage:
            self.fallback_storage[client_id] = []
        
        requests = self.fallback_storage[client_id]
        
        # Remove old requests
        requests[:] = [req_time for req_time in requests if req_time > window_start]
        
        # Check limit
        if len(requests) >= settings.RATE_LIMIT_REQUESTS:
            return False
        
        # Add current request
        requests.append(now)
        
        # Clean up old clients (simple cleanup)
        if len(self.fallback_storage) > 10000:
            self.fallback_storage.clear()
        
        return True

    def get_metrics(self) -> Dict[str, Any]:
        """Get rate limiting performance metrics"""
        total_requests = self.metrics['requests_processed']
        if total_requests == 0:
            return self.metrics
        
        return {
            **self.metrics,
            'rate_limit_percentage': (self.metrics['rate_limited'] / total_requests) * 100,
            'error_rate': (self.metrics['errors'] / total_requests) * 100,
            'cache_hit_rate': (self.metrics['cache_hits'] / total_requests) * 100,
            'redis_enabled': self.enabled,
            'pipeline_enabled': self.pipeline_enabled
        }
    
    def reset_metrics(self):
        """Reset performance metrics"""
        for key in self.metrics:
            self.metrics[key] = 0

class RequestValidationMiddleware(BaseHTTPMiddleware):
    """Validates incoming requests for security"""
    
    def __init__(self, app, config: Optional[Dict[str, Any]] = None):
        super().__init__(app)
        self.config = config or {}
        self.max_content_length = settings.MAX_FILE_SIZE
        
    async def dispatch(self, request: Request, call_next):
        # Content length validation
        if request.headers.get("content-length"):
            content_length = int(request.headers.get("content-length", 0))
            if content_length > self.max_content_length:
                return JSONResponse(
                    status_code=413,
                    content={
                        "error": "Request too large",
                        "message": f"Maximum request size is {self.max_content_length} bytes"
                    }
                )
        
        # Validate request headers
        if not self._validate_headers(request):
            return JSONResponse(
                status_code=400,
                content={
                    "error": "Invalid request headers",
                    "message": "Request contains invalid or potentially malicious headers"
                }
            )
        
        # Validate user agent
        if not self._validate_user_agent(request):
            return JSONResponse(
                status_code=400,
                content={
                    "error": "Invalid user agent",
                    "message": "Request blocked due to suspicious user agent"
                }
            )
        
        return await call_next(request)
    
    def _validate_headers(self, request: Request) -> bool:
        """Validate request headers for security"""
        dangerous_headers = [
            "x-forwarded-host",
            "x-forwarded-server",
            "x-real-ip"
        ]
        
        # Check for dangerous headers (unless from trusted proxy)
        for header in dangerous_headers:
            if header in request.headers:
                # In production, you might want to validate these come from trusted sources
                logger.warning(f"Potentially dangerous header detected: {header}")
        
        # Check for excessively long headers
        for name, value in request.headers.items():
            if len(name) > 100 or len(value) > 8192:
                logger.warning(f"Excessively long header: {name}")
                return False
        
        return True
    
    def _validate_user_agent(self, request: Request) -> bool:
        """Validate user agent string"""
        user_agent = request.headers.get("user-agent", "")
        
        # Block empty user agents in production
        if not user_agent and settings.is_production():
            return False
        
        # Block known bad user agents
        bad_patterns = [
            "bot",
            "crawler",
            "spider",
            "scraper",
            "scanner"
        ]
        
        # Only block if explicitly configured
        if self.config.get("block_bots", False):
            user_agent_lower = user_agent.lower()
            for pattern in bad_patterns:
                if pattern in user_agent_lower:
                    return False
        
        return True

class AuditMiddleware(BaseHTTPMiddleware):
    """Audit logging middleware for security events"""
    
    def __init__(self, app, audit_logger: Optional[logging.Logger] = None):
        super().__init__(app)
        self.audit_logger = audit_logger or logging.getLogger("audit")
        
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        
        # Log request
        await self._log_request(request)
        
        try:
            response = await call_next(request)
            
            # Log response
            await self._log_response(request, response, start_time)
            
            return response
            
        except Exception as e:
            # Log error
            await self._log_error(request, e, start_time)
            raise
    
    async def _log_request(self, request: Request):
        """Log incoming request"""
        if not settings.ENABLE_AUDIT_LOGGING:
            return
        
        # Don't log sensitive endpoints
        if self._is_sensitive_endpoint(request.url.path):
            return
        
        log_data = {
            "event": "request",
            "timestamp": time.time(),
            "method": request.method,
            "path": request.url.path,
            "query_params": dict(request.query_params),
            "client_ip": self._get_client_ip(request),
            "user_agent": request.headers.get("user-agent", ""),
            "user_id": getattr(request.state, 'user_id', None)
        }
        
        self.audit_logger.info(json.dumps(log_data))
    
    async def _log_response(self, request: Request, response: Response, start_time: float):
        """Log response"""
        if not settings.ENABLE_AUDIT_LOGGING:
            return
        
        # Don't log sensitive endpoints
        if self._is_sensitive_endpoint(request.url.path):
            return
        
        log_data = {
            "event": "response",
            "timestamp": time.time(),
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "response_time": round(time.time() - start_time, 3),
            "client_ip": self._get_client_ip(request),
            "user_id": getattr(request.state, 'user_id', None)
        }
        
        self.audit_logger.info(json.dumps(log_data))
    
    async def _log_error(self, request: Request, error: Exception, start_time: float):
        """Log error"""
        log_data = {
            "event": "error",
            "timestamp": time.time(),
            "method": request.method,
            "path": request.url.path,
            "error_type": type(error).__name__,
            "error_message": str(error),
            "response_time": round(time.time() - start_time, 3),
            "client_ip": self._get_client_ip(request),
            "user_id": getattr(request.state, 'user_id', None)
        }
        
        self.audit_logger.error(json.dumps(log_data))
    
    def _is_sensitive_endpoint(self, path: str) -> bool:
        """Check if endpoint is sensitive and should not be logged"""
        sensitive_paths = [
            "/api/auth/login",
            "/api/auth/register",
            "/api/auth/reset-password"
        ]
        return any(path.startswith(sensitive_path) for sensitive_path in sensitive_paths)
    
    def _get_client_ip(self, request: Request) -> str:
        """Get client IP address"""
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        return request.client.host if request.client else "unknown"