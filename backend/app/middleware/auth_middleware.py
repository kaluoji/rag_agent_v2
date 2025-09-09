from typing import Optional
import time
import logging
from fastapi import Request, Response, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.auth.security import rate_limit_service, security_service
from app.services.audit_service import get_audit_service

logger = logging.getLogger(__name__)

class AuthMiddleware(BaseHTTPMiddleware):
    """
    Middleware de autenticación y autorización.
    Maneja rate limiting, logging de auditoría y validación de tokens.
    """
    
    def __init__(self, app, excluded_paths: Optional[list] = None):
        super().__init__(app)
        # Rutas que no requieren autenticación
        self.excluded_paths = excluded_paths or [
            "/",
            "/api/openapi.json",
            "/api/auth/login",
            "/api/auth/register",
            "/api/auth/azure/login",
            "/api/auth/azure/callback",
            "/api/auth/refresh",
            "/api/test",
            "/api/health",
            "/api/ready",
            "/api/live",
            "/api/version",
            "/health",
            "/ready",
            "/live",
            "/version",
            "/metrics",
            "/docs", 
            "/redoc",
            "/openapi.json",
            "/favicon.ico"
        ]
    
    async def dispatch(self, request: Request, call_next):
        """
        Procesar request a través del middleware.
        
        Args:
            request: Request entrante
            call_next: Siguiente middleware/handler
            
        Returns:
            Response procesada
        """
        start_time = time.time()
        
        # Obtener información del cliente
        client_ip = self._get_client_ip(request)
        user_agent = request.headers.get("user-agent", "")
        method = request.method
        path = request.url.path
        
        # Log de request entrante
        logger.debug(f"{method} {path} from {client_ip}")
        
        try:
            # 1. Rate Limiting
            await self._check_rate_limit(request, client_ip)
            
            # 2. Verificar si la ruta requiere autenticación
            requires_auth = not self._is_excluded_path(path)
            
            # 3. Validar autenticación si es requerida
            user = None
            if requires_auth:
                user = await self._validate_authentication(request)
            
            # 4. Procesar request
            response = await call_next(request)
            
            # 5. Log de auditoría para requests exitosos
            processing_time = time.time() - start_time
            await self._log_request(
                request=request,
                response=response,
                user=user,
                processing_time=processing_time,
                success=True
            )
            
            # 6. Agregar headers de seguridad
            self._add_security_headers(response, path)
            
            return response
            
        except HTTPException as e:
            # Crear response de error
            error_response = JSONResponse(
                status_code=e.status_code,
                content={"detail": e.detail}
            )
            
            # Log de auditoría para requests fallidos
            processing_time = time.time() - start_time
            await self._log_request(
                request=request,
                response=error_response,
                user=None,
                processing_time=processing_time,
                success=False,
                error_message=e.detail
            )
            
            # Agregar headers de seguridad incluso en errores
            self._add_security_headers(error_response, path)
            
            return error_response
            
        except Exception as e:
            # Error inesperado
            logger.error(f"Error inesperado en middleware: {e}")
            
            error_response = JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"detail": "Internal server error"}
            )
            
            # Log de auditoría para errores del servidor
            processing_time = time.time() - start_time
            await self._log_request(
                request=request,
                response=error_response,
                user=None,
                processing_time=processing_time,
                success=False,
                error_message=str(e)
            )
            
            self._add_security_headers(error_response, path)
            return error_response
    
    async def _check_rate_limit(self, request: Request, client_ip: str):
        """
        Verificar rate limiting.
        
        Args:
            request: Request object
            client_ip: IP del cliente
        """
        # Usar IP como identificador principal
        identifier = client_ip
        
        # Si hay autenticación, usar user_id como identificador
        auth_header = request.headers.get("authorization")
        if auth_header and auth_header.startswith("Bearer "):
            try:
                # Intentar extraer user_id del token sin validar completamente
                token = auth_header.split(" ")[1]
                from app.auth.jwt_handler import jwt_handler
                token_data = jwt_handler.verify_token(token)
                identifier = f"user_{token_data.user_id}"
            except:
                # Si falla, usar IP
                pass
        
        # Verificar rate limit
        is_limited = await rate_limit_service.is_rate_limited(identifier)
        if is_limited:
            # Obtener información para headers
            rate_info = await rate_limit_service.get_rate_limit_info(identifier)
            
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded",
                headers={
                    "X-RateLimit-Limit": str(rate_info["limit"]),
                    "X-RateLimit-Remaining": str(rate_info["remaining"]),
                    "X-RateLimit-Reset": str(rate_info["reset"]),
                    "Retry-After": str(rate_info["window"])
                }
            )
        
        # Agregar headers de rate limit a request para uso posterior
        rate_info = await rate_limit_service.get_rate_limit_info(identifier)
        request.state.rate_limit_info = rate_info
    
    def _is_excluded_path(self, path: str) -> bool:
        """
        Verificar si una ruta está excluida de autenticación.
        
        Args:
            path: Ruta a verificar
            
        Returns:
            True si está excluida
        """
        # Verificación exacta
        if path in self.excluded_paths:
            return True
        
        # Verificación de patrones (por ejemplo, archivos estáticos)
        if path.startswith("/static/") or path.startswith("/reports/"):
            return True
        
        return False
    
    async def _validate_authentication(self, request: Request):
        """
        Validar autenticación del request.
        
        Args:
            request: Request object
            
        Returns:
            Usuario autenticado
        """
        auth_header = request.headers.get("authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid authorization header",
                headers={"WWW-Authenticate": "Bearer"}
            )
        
        try:
            # Extraer y validar token
            token = auth_header.split(" ")[1]
            from app.auth.jwt_handler import jwt_handler
            
            # Verificar si el token está en la blacklist
            if jwt_handler.is_token_revoked(token):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token has been revoked",
                    headers={"WWW-Authenticate": "Bearer"}
                )
            
            token_data = jwt_handler.verify_token(token)
            
            # Obtener usuario
            from app.services.user_service import get_user_service
            user_service = get_user_service()
            user = await user_service.get_user_by_id(token_data.user_id)
            
            if not user or not user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User not found or inactive"
                )
            
            # Agregar usuario al state del request
            request.state.user = user
            return user
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error validando autenticación: {e}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials"
            )
    
    def _get_client_ip(self, request: Request) -> str:
        """
        Obtener IP real del cliente.
        
        Args:
            request: Request object
            
        Returns:
            IP del cliente
        """
        # Verificar headers de proxy
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip
        
        return request.client.host if request.client else "unknown"
    
    async def _log_request(
        self,
        request: Request,
        response: Response,
        user = None,
        processing_time: float = 0,
        success: bool = True,
        error_message: Optional[str] = None
    ):
        """
        Log de auditoría para el request.
        
        Args:
            request: Request object
            response: Response object
            user: Usuario autenticado (opcional)
            processing_time: Tiempo de procesamiento
            success: Si el request fue exitoso
            error_message: Mensaje de error si aplica
        """
        try:
            audit_service = get_audit_service()
            
            # Determinar acción basada en el endpoint
            action = self._determine_action(request.method, request.url.path)
            
            await audit_service.log_action(
                user_id=user.id if user else None,
                action=action,
                resource=request.url.path,
                details={
                    "method": request.method,
                    "query_params": dict(request.query_params),
                    "processing_time": round(processing_time, 3),
                    "status_code": response.status_code if hasattr(response, 'status_code') else None
                },
                ip_address=self._get_client_ip(request),
                user_agent=request.headers.get("user-agent"),
                endpoint=request.url.path,
                method=request.method,
                success=success,
                error_message=error_message
            )
            
        except Exception as e:
            # No fallar por error de logging
            logger.error(f"Error logging audit: {e}")
    
    def _determine_action(self, method: str, path: str) -> str:
        """
        Determinar acción de auditoría basada en método y ruta.
        
        Args:
            method: Método HTTP
            path: Ruta del endpoint
            
        Returns:
            Acción para auditoría
        """
        # Mapeo básico de acciones
        if "login" in path:
            return "login"
        elif "logout" in path:
            return "logout"
        elif "query" in path:
            return "query" if method == "POST" else "view_query"
        elif "report" in path:
            return "generate_report" if method == "POST" else "view_report"
        elif "user" in path:
            if method == "POST":
                return "create_user"
            elif method == "PUT" or method == "PATCH":
                return "update_user"
            elif method == "DELETE":
                return "delete_user"
            else:
                return "view_user"
        else:
            return f"{method.lower()}_{path.split('/')[-1] if path != '/' else 'root'}"
    
    def _add_security_headers(self, response: Response, path: str = ""):
        """
        Agregar headers de seguridad a la response.
        
        Args:
            response: Response object
        """


        # Headers de seguridad estándar
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # No aplicar CSP a endpoints de documentación
        is_docs_endpoint = path in ["/docs", "/redoc", "/openapi.json"]
        if not is_docs_endpoint:
            response.headers["Content-Security-Policy"] = "default-src 'self'"
        else:
            logger.info(f"AuthMiddleware: CSP skipped for docs endpoint: {path}")
        
        # Agregar headers de rate limiting si están disponibles
        if hasattr(response, 'status_code') and response.status_code != 500:
            # Solo agregar si no hay error del servidor
            response.headers["X-RateLimit-Limit"] = "100"  # Valor por defecto
            response.headers["X-RateLimit-Remaining"] = "99"  # Valor por defecto

class CORSSecurityMiddleware(BaseHTTPMiddleware):
    """
    Middleware CORS con validación de security mejorada.
    """
    
    def __init__(self, app, allowed_origins: list = None):
        super().__init__(app)
        self.allowed_origins = allowed_origins or [
            "http://localhost:3000",
            "http://localhost:5173",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "https://yourdomain.com"  # Agregar dominios de producción
        ]
    
    async def dispatch(self, request: Request, call_next):
        """Procesar CORS con validación de seguridad."""
        origin = request.headers.get("origin")
        
        # Debug log
        if origin:
            logger.info(f"CORS check: origin={origin}, allowed={self.allowed_origins}")

        # Validar origin contra lista permitida
        if origin and origin not in self.allowed_origins:
            logger.warning(f"CORS violation: origin {origin} not allowed. Allowed origins: {self.allowed_origins}")
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Origin not allowed"}
            )
        
        response = await call_next(request)
        
        # Agregar headers CORS solo para origins válidos
        if origin in self.allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
            response.headers["Access-Control-Allow-Credentials"] = "true"
        
        return response