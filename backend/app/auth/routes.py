from typing import Optional, List
from datetime import datetime, timedelta
import secrets
import logging
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse

from app.auth.models import (
    User, UserCreate, UserUpdate, UserResponse, Token, LoginRequest,
    RefreshTokenRequest, AzureLoginRequest, PasswordResetRequest,
    PasswordResetConfirm, MFASetupResponse, MFAVerifyRequest,
    Permission
)
from app.auth.jwt_handler import jwt_handler
from app.auth.oauth_provider import get_azure_oauth
from app.auth.security import (
    security_service, rate_limit_service,
    get_current_user, get_current_active_user, require_permissions
)
from app.services.user_service import get_user_service
from app.services.audit_service import get_audit_service
from app.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter()
security = HTTPBearer()

# ============================================================================
# ENDPOINTS DE AUTENTICACIÓN
# ============================================================================

@router.post("/login", response_model=Token)
async def login(
    login_data: LoginRequest,
    request: Request,
    response: Response
):
    """
    Iniciar sesión con credenciales locales.
    
    Args:
        login_data: Credenciales de login
        request: Request object
        response: Response object para cookies
    
    Returns:
        Token de acceso y información del usuario
    """
    try:
        # Rate limiting por IP
        client_ip = request.client.host
        is_limited = await rate_limit_service.is_rate_limited(f"login_{client_ip}")
        if is_limited:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Please try again later."
            )
        
        # Autenticar usuario
        user_service = get_user_service()
        user = await user_service.authenticate_user(
            login_data.username, 
            login_data.password
        )
        
        if not user:
            # Log intento fallido
            audit_service = get_audit_service()
            await audit_service.log_action(
                user_id=None,
                action="failed_login",
                resource="/auth/login",
                details={"username": login_data.username, "reason": "invalid_credentials"},
                ip_address=client_ip,
                success=False,
                error_message="Invalid credentials"
            )
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials"
            )
        
        # Crear sesión
        session = await security_service.create_session(user, request)
        
        # Generar tokens
        tokens = jwt_handler.create_user_tokens(user, session.session_token)
        
        # Crear respuesta
        user_response = UserResponse.from_orm(user)
        user_response.permissions = user.get_permissions()
        
        token_response = Token(
            access_token=tokens["access_token"],
            refresh_token=tokens["refresh_token"],
            token_type="bearer",
            expires_in=tokens["expires_in"],
            user=user_response
        )
        
        # Configurar cookie segura para refresh token si se solicita
        if login_data.remember_me:
            response.set_cookie(
                key="refresh_token",
                value=tokens["refresh_token"],
                max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
                httponly=True,
                secure=True,  # Solo HTTPS en producción
                samesite="strict"
            )
        
        # Log login exitoso
        audit_service = get_audit_service()
        await audit_service.log_action(
            user_id=user.id,
            action="login",
            resource="/auth/login",
            details={"session_id": session.session_token[:8]},
            ip_address=client_ip,
            success=True
        )
        
        logger.info(f"Login exitoso para usuario: {user.username}")
        return token_response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error en login: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error during login"
        )

@router.post("/refresh", response_model=Token)
async def refresh_token(
    refresh_data: RefreshTokenRequest,
    request: Request
):
    """
    Refrescar token de acceso.
    
    Args:
        refresh_data: Datos del refresh token
        request: Request object
    
    Returns:
        Nuevos tokens
    """
    try:
        # Verificar refresh token
        token_data = jwt_handler.verify_token(refresh_data.refresh_token, "refresh")
        
        # Obtener usuario
        user_service = get_user_service()
        user = await user_service.get_user_by_id(token_data.user_id)
        
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive"
            )
        
        # Verificar sesión activa
        session = await security_service.validate_session(token_data.session_id)
        if not session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session"
            )
        
        # Generar nuevos tokens
        tokens = jwt_handler.create_user_tokens(user, session.session_token)
        
        # Crear respuesta
        user_response = UserResponse.from_orm(user)
        user_response.permissions = user.get_permissions()
        
        token_response = Token(
            access_token=tokens["access_token"],
            refresh_token=tokens["refresh_token"],
            token_type="bearer",
            expires_in=tokens["expires_in"],
            user=user_response
        )
        
        # Log refresh
        audit_service = get_audit_service()
        await audit_service.log_action(
            user_id=user.id,
            action="token_refresh",
            resource="/auth/refresh",
            ip_address=request.client.host,
            success=True
        )
        
        return token_response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error en refresh token: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )

@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_active_user)
):
    """
    Cerrar sesión del usuario actual.
    
    Args:
        request: Request object
        response: Response object
        current_user: Usuario autenticado
    
    Returns:
        Confirmación de logout
    """
    try:
        # Extraer token de la cabecera
        auth_header = request.headers.get("authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
            token_data = jwt_handler.verify_token(token)
            
            # Revocar sesión
            if hasattr(token_data, 'session_id'):
                await security_service.revoke_session(token_data.session_id)
        
        # Limpiar cookie de refresh token
        response.delete_cookie("refresh_token")
        
        # Log logout
        audit_service = get_audit_service()
        await audit_service.log_action(
            user_id=current_user.id,
            action="logout",
            resource="/auth/logout",
            ip_address=request.client.host,
            success=True
        )
        
        logger.info(f"Logout exitoso para usuario: {current_user.username}")
        return {"message": "Successfully logged out"}
        
    except Exception as e:
        logger.error(f"Error en logout: {e}")
        return {"message": "Logged out with warnings"}

# ============================================================================
# ENDPOINTS DE OAUTH / AZURE AD
# ============================================================================

@router.get("/azure/login")
async def azure_login(redirect_uri: str, state: Optional[str] = None):
    """
    Iniciar flujo de login con Azure AD.
    
    Args:
        redirect_uri: URI de redirección después del login
        state: Parámetro de estado para CSRF protection
    
    Returns:
        URL de autorización de Azure AD
    """
    try:
        auth_url = get_azure_oauth().get_authorization_url(redirect_uri, state)
        return {"authorization_url": auth_url}
        
    except Exception as e:
        logger.error(f"Error generando URL de Azure login: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error initiating Azure login"
        )

@router.post("/azure/callback", response_model=Token)
async def azure_callback(
    azure_data: AzureLoginRequest,
    request: Request,
    response: Response
):
    """
    Manejar callback de Azure AD después del login.
    
    Args:
        azure_data: Datos del callback de Azure
        request: Request object
        response: Response object
    
    Returns:
        Token de acceso y información del usuario
    """
    try:
        # Intercambiar código por token
        oauth_result = await get_azure_oauth().exchange_code_for_token(
            azure_data.authorization_code,
            azure_data.redirect_uri
        )
        
        user_info = oauth_result["user_info"]
        
        # Buscar usuario existente
        user_service = get_user_service()
        user = await user_service.get_user_by_azure_object_id(
            user_info["azure_object_id"]
        )
        
        # Si no existe, crear usuario
        if not user:
            user = await user_service.create_oauth_user(
                email=user_info["email"],
                username=user_info["username"],
                full_name=user_info["full_name"],
                azure_object_id=user_info["azure_object_id"],
                oauth_provider="azure"
            )
            
            logger.info(f"Nuevo usuario OAuth creado: {user.username}")
        
        # Crear sesión
        session = await security_service.create_session(user, request)
        
        # Generar tokens
        tokens = jwt_handler.create_user_tokens(user, session.session_token)
        
        # Crear respuesta
        user_response = UserResponse.from_orm(user)
        user_response.permissions = user.get_permissions()
        
        token_response = Token(
            access_token=tokens["access_token"],
            refresh_token=tokens["refresh_token"],
            token_type="bearer",
            expires_in=tokens["expires_in"],
            user=user_response
        )
        
        # Log login OAuth
        audit_service = get_audit_service()
        await audit_service.log_action(
            user_id=user.id,
            action="oauth_login",
            resource="/auth/azure/callback",
            details={"provider": "azure", "session_id": session.session_token[:8]},
            ip_address=request.client.host,
            success=True
        )
        
        logger.info(f"Login OAuth exitoso para usuario: {user.username}")
        return token_response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error en Azure callback: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error processing Azure login"
        )

# ============================================================================
# ENDPOINTS DE GESTIÓN DE USUARIOS
# ============================================================================

@router.post("/register", response_model=UserResponse)
async def register(
    user_data: UserCreate,
    request: Request,
    current_user: User = Depends(require_permissions(Permission.MANAGE_USERS))
):
    """
    Registrar nuevo usuario (solo administradores).
    
    Args:
        user_data: Datos del usuario a crear
        request: Request object
        current_user: Usuario autenticado con permisos
    
    Returns:
        Usuario creado
    """
    try:
        user_service = get_user_service()
        user = await user_service.create_user(user_data)
        
        # Crear respuesta
        user_response = UserResponse.from_orm(user)
        user_response.permissions = user.get_permissions()
        
        # Log creación de usuario
        audit_service = get_audit_service()
        await audit_service.log_action(
            user_id=current_user.id,
            action="create_user",
            resource=f"/auth/register",
            details={"created_user_id": user.id, "role": user.role},
            ip_address=request.client.host,
            success=True
        )
        
        logger.info(f"Usuario registrado por {current_user.username}: {user.username}")
        return user_response
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error registrando usuario: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error creating user"
        )

@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_active_user)
):
    """
    Obtener información del usuario actual.
    
    Args:
        current_user: Usuario autenticado
    
    Returns:
        Información del usuario
    """
    user_response = UserResponse.from_orm(current_user)
    user_response.permissions = current_user.get_permissions()
    return user_response

@router.put("/me", response_model=UserResponse)
async def update_current_user(
    user_data: UserUpdate,
    request: Request,
    current_user: User = Depends(get_current_active_user)
):
    """
    Actualizar información del usuario actual.
    
    Args:
        user_data: Datos a actualizar
        request: Request object
        current_user: Usuario autenticado
    
    Returns:
        Usuario actualizado
    """
    try:
        # Restricciones: usuario no puede cambiar su propio rol
        if user_data.role is not None:
            user_data.role = None
        
        user_service = get_user_service()
        updated_user = await user_service.update_user(current_user.id, user_data)
        
        if not updated_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Crear respuesta
        user_response = UserResponse.from_orm(updated_user)
        user_response.permissions = updated_user.get_permissions()
        
        # Log actualización
        audit_service = get_audit_service()
        await audit_service.log_action(
            user_id=current_user.id,
            action="update_profile",
            resource="/auth/me",
            details=user_data.dict(exclude_none=True),
            ip_address=request.client.host,
            success=True
        )
        
        logger.info(f"Usuario actualizado: {current_user.username}")
        return user_response
        
    except Exception as e:
        logger.error(f"Error actualizando usuario: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error updating user"
        )

@router.post("/revoke-sessions")
async def revoke_all_sessions(
    request: Request,
    current_user: User = Depends(get_current_active_user)
):
    """
    Revocar todas las sesiones del usuario actual.
    
    Args:
        request: Request object
        current_user: Usuario autenticado
    
    Returns:
        Número de sesiones revocadas
    """
    try:
        revoked_count = await security_service.revoke_all_user_sessions(current_user.id)
        
        # Log revocación de sesiones
        audit_service = get_audit_service()
        await audit_service.log_action(
            user_id=current_user.id,
            action="revoke_all_sessions",
            resource="/auth/revoke-sessions",
            details={"revoked_count": revoked_count},
            ip_address=request.client.host,
            success=True
        )
        
        logger.info(f"Sesiones revocadas para {current_user.username}: {revoked_count}")
        return {"message": f"Revoked {revoked_count} sessions"}
        
    except Exception as e:
        logger.error(f"Error revocando sesiones: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error revoking sessions"
        )

# ============================================================================
# ENDPOINTS ADMINISTRATIVOS
# ============================================================================

@router.get("/users", response_model=List[UserResponse])
async def list_users(
    skip: int = 0,
    limit: int = 100,
    role: Optional[str] = None,
    is_active: Optional[bool] = None,
    current_user: User = Depends(require_permissions(Permission.MANAGE_USERS))
):
    """
    Listar usuarios (solo administradores).
    
    Args:
        skip: Número de usuarios a saltar
        limit: Límite de usuarios a retornar
        role: Filtrar por rol
        is_active: Filtrar por estado activo
        current_user: Usuario autenticado con permisos
    
    Returns:
        Lista de usuarios
    """
    try:
        user_service = get_user_service()
        users = await user_service.get_users_list(
            skip=skip,
            limit=limit,
            role=role,
            is_active=is_active
        )
        
        return users
        
    except Exception as e:
        logger.error(f"Error obteniendo lista de usuarios: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error retrieving users"
        )

@router.put("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    request: Request,
    current_user: User = Depends(require_permissions(Permission.MANAGE_USERS))
):
    """
    Actualizar usuario específico (solo administradores).
    
    Args:
        user_id: ID del usuario a actualizar
        user_data: Datos a actualizar
        request: Request object
        current_user: Usuario autenticado con permisos
    
    Returns:
        Usuario actualizado
    """
    try:
        user_service = get_user_service()
        updated_user = await user_service.update_user(user_id, user_data)
        
        if not updated_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Crear respuesta
        user_response = UserResponse.from_orm(updated_user)
        user_response.permissions = updated_user.get_permissions()
        
        # Log actualización administrativa
        audit_service = get_audit_service()
        await audit_service.log_action(
            user_id=current_user.id,
            action="admin_update_user",
            resource=f"/auth/users/{user_id}",
            details={"target_user_id": user_id, "changes": user_data.dict(exclude_none=True)},
            ip_address=request.client.host,
            success=True
        )
        
        logger.info(f"Usuario {user_id} actualizado por admin {current_user.username}")
        return user_response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error actualizando usuario administrativamente: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error updating user"
        )

# ============================================================================
# ENDPOINTS DE SALUD Y CONFIGURACIÓN
# ============================================================================

@router.get("/config")
async def get_auth_config():
    """
    Obtener configuración pública de autenticación.
    
    Returns:
        Configuración de autenticación
    """
    return {
        "oauth_providers": {
            "azure": {
                "enabled": bool(settings.AZURE_CLIENT_ID),
                "client_id": settings.AZURE_CLIENT_ID if settings.AZURE_CLIENT_ID else None
            }
        },
        "features": {
            "registration_enabled": False,  # Solo admins pueden crear usuarios
            "password_reset_enabled": False,  # Implementar si es necesario
            "mfa_enabled": False  # Implementar MFA en futuras versiones
        },
        "security": {
            "session_timeout_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
            "password_requirements": {
                "min_length": 8,
                "require_uppercase": True,
                "require_lowercase": True,
                "require_numbers": True,
                "require_special_chars": True
            }
        }
    }