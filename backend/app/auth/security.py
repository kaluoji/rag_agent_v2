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
from app.auth.token_blacklist_service import token_blacklist_service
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
        Obtener usuario actual basado en token JWT.

        Args:
            credentials: Credenciales del header Authorization
            request: Request object para logging

        Returns:
            Usuario autenticado
        """
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

        if credentials is None:
            raise credentials_exception

        try:
            # SECURITY FIX: Check if token is revoked before proceeding
            if self.jwt_handler.is_token_revoked(credentials.credentials):
                logger.warning(f"Attempted access with revoked token")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token has been revoked",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            # Verificar y decodificar token
            token_data = self.jwt_handler.verify_token(credentials.credentials)

            # Obtener usuario
            user_service = get_user_service()
            user = await user_service.get_user_by_id(token_data.user_id)

            if user is None:
                logger.warning(f"Token válido pero usuario {token_data.user_id} no encontrado")
                raise credentials_exception

            # Actualizar última actividad si hay request
            if request:
                await self._update_last_activity(user, request)

            return user

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error en autenticación: {e}")
            raise credentials_exception

    async def get_current_active_user(
        self,
        current_user: User = Depends(lambda: security_service.get_current_user)
    ) -> User:
        """
        Obtener usuario actual verificando que esté activo.

        Args:
            current_user: Usuario actual

        Returns:
            Usuario activo
        """
        if not current_user.is_active:
            logger.warning(f"Intento de acceso con usuario inactivo: {current_user.username}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Inactive user"
            )

        return current_user

    def require_permissions(self, required_permissions: List[Permission]):
        """
        Crear dependencia que requiere permisos específicos.

        Args:
            required_permissions: Lista de permisos requeridos

        Returns:
            Función de verificación de permisos
        """
        async def permission_checker(
            current_user: User = Depends(lambda: security_service.get_current_active_user)
        ) -> User:
            user_permissions = current_user.get_permissions()

            # Verificar si el usuario tiene todos los permisos requeridos
            if not all(perm in user_permissions for perm in required_permissions):
                missing_perms = [perm for perm in required_permissions if perm not in user_permissions]
                logger.warning(
                    f"Usuario {current_user.username} no tiene permisos requeridos. "
                    f"Faltantes: {[p.value for p in missing_perms]}"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Insufficient permissions. Required: {[p.value for p in required_permissions]}"
                )

            return current_user

        return permission_checker

    def require_roles(self, required_roles: List[str]):
        """
        Crear dependencia que requiere roles específicos.

        Args:
            required_roles: Lista de roles requeridos

        Returns:
            Función de verificación de roles
        """
        async def role_checker(
            current_user: User = Depends(lambda: security_service.get_current_active_user)
        ) -> User:
            if current_user.role not in required_roles:
                logger.warning(
                    f"Usuario {current_user.username} intentó acceder sin rol requerido. "
                    f"Rol actual: {current_user.role}, Requeridos: {required_roles}"
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Role access denied. Required roles: {', '.join(required_roles)}"
                )

            return current_user

        return role_checker

    async def create_session(self, user: User, request: Request) -> UserSession:
        """
        Crear nueva sesión de usuario.

        Args:
            user: Usuario
            request: Request object

        Returns:
            Sesión creada
        """
        session_token = secrets.token_urlsafe(32)
        expires_at = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        # Extraer información del request
        ip_address = self._get_client_ip(request)
        user_agent = request.headers.get("user-agent", "")

        user_service = get_user_service()
        session = await user_service.create_user_session(
            user_id=user.id,
            session_token=session_token,
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent
        )

        logger.info(f"Nueva sesión creada para usuario {user.username} desde IP {ip_address}")
        return session

    async def revoke_session(self, session_token: str) -> bool:
        """
        Revocar sesión específica.

        Args:
            session_token: Token de sesión a revocar

        Returns:
            True si se revocó exitosamente
        """
        user_service = get_user_service()
        success = await user_service.revoke_session(session_token)

        if success:
            logger.info(f"Sesión revocada: {session_token[:8]}...")

        return success
    
    async def revoke_access_token(self, token: str, reason: str = "manual_revocation") -> bool:
        """
        Revocar un token de acceso JWT específico agregándolo a la blacklist.
        
        Args:
            token: Token JWT a revocar
            reason: Razón de la revocación
            
        Returns:
            True si se revocó exitosamente
        """
        success = self.jwt_handler.revoke_token(token, reason)
        
        if success:
            logger.info(f"Token de acceso revocado por razón: {reason}")
        else:
            logger.error(f"Error revocando token de acceso")
            
        return success
    
    async def revoke_all_user_tokens(self, user_id: int, reason: str = "security_action") -> dict:
        """
        Revocar todos los tokens activos de un usuario.
        Esto incluye tanto sesiones como tokens de acceso activos.
        
        Args:
            user_id: ID del usuario
            reason: Razón de la revocación
            
        Returns:
            Diccionario con estadísticas de revocación
        """
        # Revocar sesiones en base de datos
        revoked_sessions = await self.revoke_all_user_sessions(user_id)
        
        # Para tokens JWT activos, necesitaríamos una forma de enumerarlos
        # En un sistema completo, podrías mantener una lista de tokens activos por usuario
        # Por ahora, el blacklist se manejará a nivel de jti cuando los tokens se usen
        
        logger.info(f"Revocados {revoked_sessions} sesiones para usuario {user_id} por razón: {reason}")
        
        return {
            "revoked_sessions": revoked_sessions,
            "reason": reason,
            "timestamp": datetime.utcnow().isoformat()
        }

    async def revoke_all_user_sessions(self, user_id: int) -> int:
        """
        Revocar todas las sesiones de un usuario.

        Args:
            user_id: ID del usuario

        Returns:
            Número de sesiones revocadas
        """
        user_service = get_user_service()
        revoked_count = await user_service.revoke_all_user_sessions(user_id)

        logger.info(f"Revocadas {revoked_count} sesiones para usuario {user_id}")
        return revoked_count

    async def validate_session(self, session_token: str) -> Optional[UserSession]:
        """
        Validar si una sesión está activa y no expirada.

        Args:
            session_token: Token de sesión

        Returns:
            Sesión si es válida, None si no
        """
        user_service = get_user_service()
        session = await user_service.get_session_by_token(session_token)

        if not session:
            return None

        if not session.is_active or session.expires_at < datetime.utcnow():
            # Marcar sesión como inactiva si expiró
            if session.expires_at < datetime.utcnow():
                await user_service.revoke_session(session_token)
            return None

        return session
    
    def get_token_blacklist_stats(self) -> dict:
        """
        Obtener estadísticas del sistema de blacklist de tokens.
        
        Returns:
            Diccionario con estadísticas de la blacklist
        """
        return token_blacklist_service.get_blacklist_stats()
    
    def health_check_token_blacklist(self) -> dict:
        """
        Verificar el estado de salud del sistema de blacklist.
        
        Returns:
            Estado de salud del blacklist
        """
        return token_blacklist_service.health_check()

    def _get_client_ip(self, request: Request) -> str:
        """
        Obtener IP real del cliente considerando proxies.

        Args:
            request: Request object

        Returns:
            IP del cliente
        """
        # Verificar headers de proxy en orden de confianza
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            # Tomar la primera IP (la original del cliente)
            return forwarded_for.split(",")[0].strip()

        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip

        # Fallback a la IP directa
        return request.client.host if request.client else "unknown"

    async def _update_last_activity(self, user: User, request: Request):
        """
        Actualizar última actividad del usuario.

        Args:
            user: Usuario
            request: Request object
        """
        try:
            user_service = get_user_service()
            await user_service.update_last_login(user.id)
        except Exception as e:
            # No fallar por error de logging
            logger.error(f"Error actualizando última actividad: {e}")


class RateLimitService:
    """
    Servicio de rate limiting.
    En producción, usar Redis para distribuir límites entre instancias.
    """

    def __init__(self):
        # En memoria para desarrollo - usar Redis en producción
        self._requests = {}
        self.max_requests = settings.RATE_LIMIT_REQUESTS
        self.window_seconds = settings.RATE_LIMIT_WINDOW

    async def is_rate_limited(self, identifier: str) -> bool:
        """
        Verificar si un identificador está limitado por rate limiting.

        Args:
            identifier: Identificador único (IP, user_id, etc.)

        Returns:
            True si está limitado
        """
        now = datetime.utcnow()
        window_start = now - timedelta(seconds=self.window_seconds)

        # Limpiar requests antiguos
        if identifier in self._requests:
            self._requests[identifier] = [
                req_time for req_time in self._requests[identifier]
                if req_time > window_start
            ]
        else:
            self._requests[identifier] = []

        # Verificar límite
        if len(self._requests[identifier]) >= self.max_requests:
            logger.warning(f"Rate limit exceeded for: {identifier}")
            return True

        # Registrar nueva request
        self._requests[identifier].append(now)
        return False

    async def get_rate_limit_info(self, identifier: str) -> dict:
        """
        Obtener información de rate limiting para un identificador.

        Args:
            identifier: Identificador único

        Returns:
            Información de rate limiting
        """
        now = datetime.utcnow()
        window_start = now - timedelta(seconds=self.window_seconds)

        # Limpiar requests antiguos
        if identifier in self._requests:
            self._requests[identifier] = [
                req_time for req_time in self._requests[identifier]
                if req_time > window_start
            ]
            current_requests = len(self._requests[identifier])
        else:
            current_requests = 0

        remaining = max(0, self.max_requests - current_requests)
        reset_time = int((now + timedelta(seconds=self.window_seconds)).timestamp())

        return {
            "limit": self.max_requests,
            "remaining": remaining,
            "reset": reset_time,
            "window": self.window_seconds
        }


 # Instancias globales
security_service = SecurityService()
rate_limit_service = RateLimitService()

# Dependencias comunes
get_current_user = security_service.get_current_user
get_current_active_user = security_service.get_current_active_user
require_permissions = security_service.require_permissions
require_roles = security_service.require_roles