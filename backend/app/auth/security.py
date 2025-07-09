from typing import Optional, List
from datetime import datetime, timedelta
import secrets
import logging
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.config import settings
from app.auth.models import User, UserSession, Permission, TokenData
from app.auth.jwt_handler import jwt_handler
from app.services.user_service import get_user_service

logger = logging.getLogger(__name__)

# Security scheme
security = HTTPBearer(auto_error=False)

class SecurityService:
    """Servicio central de seguridad y autorización."""
    
    def __init__(self):
        self.jwt_handler = jwt_handler
        
    async def get_current_user(
        self, 
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
        request: Request = None
    ) -> User:
        """
        Obtener usuario actual desde el token JWT.
        
        Args:
            credentials: Credenciales de autorización
            request: Request object para logging
            
        Returns:
            Usuario autenticado
        """
        if not credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        try:
            # Verificar token
            token_data = self.jwt_handler.verify_token(credentials.credentials)
            
            # Obtener usuario de la base de datos
            user_service = get_user_service()
            user = await user_service.get_user_by_id(token_data.user_id)
            
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User not found"
                )
            
            if not user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User account is disabled"
                )
            
            # Actualizar última actividad si es necesario
            if request:
                await self._update_last_activity(user, request)
            
            return user
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error obteniendo usuario actual: {e}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials"
            )
    
    async def get_current_active_user(
        self, 
        current_user: User = Depends(lambda: security_service.get_current_user)
    ) -> User:
        """
        Obtener usuario actual verificando que esté activo.
        
        Args:
            current_user: Usuario desde get_current_user
            
        Returns:
            Usuario activo
        """
        if not current_user.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User account is disabled"
            )
        return current_user
    
    def require_permissions(self, *required_permissions: Permission):
        """
        Decorator para requerir permisos específicos.
        
        Args:
            required_permissions: Permisos requeridos
            
        Returns:
            Dependency function
        """
        async def permission_checker(
            current_user: User = Depends(lambda: security_service.get_current_active_user)
        ) -> User:
            user_permissions = current_user.get_permissions()
            
            for permission in required_permissions:
                if permission not in user_permissions:
                    logger.warning(
                        f"Usuario {current_user.username} intentó acceder sin permiso: {permission.value}"
                    )
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Permission denied. Required: {permission.value}"
                    )
            
            return current_user
        
        return permission_checker
    
    def require_roles(self, *required_roles: str):
        """
        Decorator para requerir roles específicos.
        
        Args:
            required_roles: Roles requeridos
            
        Returns:
            Dependency function
        """
        async def role_checker(
            current_user: User = Depends(lambda: security_service.get_current_active_user)
        ) -> User:
            if current_user.role not in required_roles:
                logger.warning(
                    f"Usuario {current_user.username} intentó acceder sin rol requerido. "
                    f"Rol actual: {current_user.role}, Requeridos: {required_roles}"
                )\n                raise HTTPException(\n                    status_code=status.HTTP_403_FORBIDDEN,\n                    detail=f"Role access denied. Required roles: {', '.join(required_roles)}"\n                )\n            \n            return current_user\n        \n        return role_checker\n    \n    async def create_session(self, user: User, request: Request) -> UserSession:\n        """\n        Crear nueva sesión de usuario.\n        \n        Args:\n            user: Usuario\n            request: Request object\n            \n        Returns:\n            Sesión creada\n        """\n        session_token = secrets.token_urlsafe(32)\n        expires_at = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)\n        \n        # Extraer información del request\n        ip_address = self._get_client_ip(request)\n        user_agent = request.headers.get("user-agent", "")\n        \n        user_service = get_user_service()\n        session = await user_service.create_user_session(\n            user_id=user.id,\n            session_token=session_token,\n            expires_at=expires_at,\n            ip_address=ip_address,\n            user_agent=user_agent\n        )\n        \n        logger.info(f"Nueva sesión creada para usuario {user.username} desde IP {ip_address}")\n        return session\n    \n    async def revoke_session(self, session_token: str) -> bool:\n        """\n        Revocar sesión específica.\n        \n        Args:\n            session_token: Token de sesión a revocar\n            \n        Returns:\n            True si se revocó exitosamente\n        """\n        user_service = get_user_service()\n        success = await user_service.revoke_session(session_token)\n        \n        if success:\n            logger.info(f"Sesión revocada: {session_token[:8]}...")\n        \n        return success\n    \n    async def revoke_all_user_sessions(self, user_id: int) -> int:\n        """\n        Revocar todas las sesiones de un usuario.\n        \n        Args:\n            user_id: ID del usuario\n            \n        Returns:\n            Número de sesiones revocadas\n        """\n        user_service = get_user_service()\n        revoked_count = await user_service.revoke_all_user_sessions(user_id)\n        \n        logger.info(f"Revocadas {revoked_count} sesiones para usuario {user_id}")\n        return revoked_count\n    \n    async def validate_session(self, session_token: str) -> Optional[UserSession]:\n        """\n        Validar si una sesión está activa y no expirada.\n        \n        Args:\n            session_token: Token de sesión\n            \n        Returns:\n            Sesión si es válida, None si no\n        """\n        user_service = get_user_service()\n        session = await user_service.get_session_by_token(session_token)\n        \n        if not session:\n            return None\n        \n        if not session.is_active or session.expires_at < datetime.utcnow():\n            # Marcar sesión como inactiva si expiró\n            if session.expires_at < datetime.utcnow():\n                await user_service.revoke_session(session_token)\n            return None\n        \n        return session\n    \n    def _get_client_ip(self, request: Request) -> str:\n        """\n        Obtener IP real del cliente considerando proxies.\n        \n        Args:\n            request: Request object\n            \n        Returns:\n            IP del cliente\n        """\n        # Verificar headers de proxy en orden de confianza\n        forwarded_for = request.headers.get("x-forwarded-for")\n        if forwarded_for:\n            # Tomar la primera IP (la original del cliente)\n            return forwarded_for.split(",")[0].strip()\n        \n        real_ip = request.headers.get("x-real-ip")\n        if real_ip:\n            return real_ip\n        \n        # Fallback a la IP directa\n        return request.client.host if request.client else "unknown"\n    \n    async def _update_last_activity(self, user: User, request: Request):\n        """\n        Actualizar última actividad del usuario.\n        \n        Args:\n            user: Usuario\n            request: Request object\n        """\n        try:\n            user_service = get_user_service()\n            await user_service.update_last_login(user.id)\n        except Exception as e:\n            # No fallar por error de logging\n            logger.error(f"Error actualizando última actividad: {e}")\n\nclass RateLimitService:\n    """\n    Servicio de rate limiting.\n    En producción, usar Redis para distribuir límites entre instancias.\n    """\n    \n    def __init__(self):\n        # En memoria para desarrollo - usar Redis en producción\n        self._requests = {}\n        self.max_requests = settings.RATE_LIMIT_REQUESTS\n        self.window_seconds = settings.RATE_LIMIT_WINDOW\n    \n    async def is_rate_limited(self, identifier: str) -> bool:\n        """\n        Verificar si un identificador está limitado por rate limiting.\n        \n        Args:\n            identifier: Identificador único (IP, user_id, etc.)\n            \n        Returns:\n            True si está limitado\n        """\n        now = datetime.utcnow()\n        window_start = now - timedelta(seconds=self.window_seconds)\n        \n        # Limpiar requests antiguos\n        if identifier in self._requests:\n            self._requests[identifier] = [\n                req_time for req_time in self._requests[identifier]\n                if req_time > window_start\n            ]\n        else:\n            self._requests[identifier] = []\n        \n        # Verificar límite\n        if len(self._requests[identifier]) >= self.max_requests:\n            logger.warning(f"Rate limit exceeded for: {identifier}")\n            return True\n        \n        # Registrar nueva request\n        self._requests[identifier].append(now)\n        return False\n    \n    async def get_rate_limit_info(self, identifier: str) -> dict:\n        """\n        Obtener información de rate limiting para un identificador.\n        \n        Args:\n            identifier: Identificador único\n            \n        Returns:\n            Información de rate limiting\n        """\n        now = datetime.utcnow()\n        window_start = now - timedelta(seconds=self.window_seconds)\n        \n        # Limpiar requests antiguos\n        if identifier in self._requests:\n            self._requests[identifier] = [\n                req_time for req_time in self._requests[identifier]\n                if req_time > window_start\n            ]\n            current_requests = len(self._requests[identifier])\n        else:\n            current_requests = 0\n        \n        remaining = max(0, self.max_requests - current_requests)\n        reset_time = int((now + timedelta(seconds=self.window_seconds)).timestamp())\n        \n        return {\n            "limit": self.max_requests,\n            "remaining": remaining,\n            "reset": reset_time,\n            "window": self.window_seconds\n        }\n\n# Instancias globales\nsecurity_service = SecurityService()\nrate_limit_service = RateLimitService()\n\n# Dependencias comunes\nget_current_user = security_service.get_current_user\nget_current_active_user = security_service.get_current_active_user\nrequire_permissions = security_service.require_permissions\nrequire_roles = security_service.require_roles