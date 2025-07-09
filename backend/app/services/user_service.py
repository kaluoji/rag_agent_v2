from typing import Optional, List
from datetime import datetime, timedelta
import secrets
import logging
from sqlalchemy.orm import Session
from sqlalchemy import and_

from app.auth.models import (
    User, UserCreate, UserUpdate, UserSession, UserResponse,
    UserRole, Permission, ROLE_PERMISSIONS
)
from app.auth.jwt_handler import jwt_handler

logger = logging.getLogger(__name__)

class UserService:
    """Servicio para gestión de usuarios y sesiones."""
    
    def __init__(self, db_session: Session = None):
        self.db = db_session
    
    async def create_user(self, user_data: UserCreate) -> User:
        """
        Crear un nuevo usuario.
        
        Args:
            user_data: Datos del usuario a crear
            
        Returns:
            Usuario creado
        """
        if not self.db:
            raise ValueError("Database session not available")
        
        try:
            # Verificar si el usuario ya existe
            existing_user = self.db.query(User).filter(
                (User.email == user_data.email) | (User.username == user_data.username)
            ).first()
            
            if existing_user:
                raise ValueError("User with this email or username already exists")
            
            # Crear nuevo usuario
            user = User(
                email=user_data.email,
                username=user_data.username,
                full_name=user_data.full_name,
                role=user_data.role,
                is_active=True,
                is_verified=False
            )
            
            # Establecer contraseña si se proporciona
            if user_data.password:
                user.set_password(user_data.password)
            
            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)
            
            logger.info(f"Usuario creado: {user.username} ({user.email})")
            return user
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error creando usuario: {e}")
            raise
    
    async def get_user_by_id(self, user_id: int) -> Optional[User]:
        """
        Obtener usuario por ID.
        
        Args:
            user_id: ID del usuario
            
        Returns:
            Usuario si existe
        """
        if not self.db:
            return None
        
        try:
            return self.db.query(User).filter(User.id == user_id).first()
        except Exception as e:
            logger.error(f"Error obteniendo usuario por ID {user_id}: {e}")
            return None
    
    async def get_user_by_email(self, email: str) -> Optional[User]:
        """
        Obtener usuario por email.
        
        Args:
            email: Email del usuario
            
        Returns:
            Usuario si existe
        """
        if not self.db:
            return None
        
        try:
            return self.db.query(User).filter(User.email == email).first()
        except Exception as e:
            logger.error(f"Error obteniendo usuario por email {email}: {e}")
            return None
    
    async def get_user_by_username(self, username: str) -> Optional[User]:
        """
        Obtener usuario por username.
        
        Args:
            username: Username del usuario
            
        Returns:
            Usuario si existe
        """
        if not self.db:
            return None
        
        try:
            return self.db.query(User).filter(User.username == username).first()
        except Exception as e:
            logger.error(f"Error obteniendo usuario por username {username}: {e}")
            return None
    
    async def get_user_by_azure_object_id(self, azure_object_id: str) -> Optional[User]:
        """
        Obtener usuario por Azure Object ID.
        
        Args:
            azure_object_id: Object ID de Azure AD
            
        Returns:
            Usuario si existe
        """
        if not self.db:
            return None
        
        try:
            return self.db.query(User).filter(User.azure_object_id == azure_object_id).first()
        except Exception as e:
            logger.error(f"Error obteniendo usuario por Azure Object ID {azure_object_id}: {e}")
            return None
    
    async def update_user(self, user_id: int, user_data: UserUpdate) -> Optional[User]:
        """
        Actualizar usuario.
        
        Args:
            user_id: ID del usuario
            user_data: Datos a actualizar
            
        Returns:
            Usuario actualizado
        """
        if not self.db:
            return None
        
        try:
            user = await self.get_user_by_id(user_id)
            if not user:
                return None
            
            # Actualizar campos proporcionados
            if user_data.full_name is not None:
                user.full_name = user_data.full_name
            
            if user_data.role is not None:
                user.role = user_data.role
            
            if user_data.is_active is not None:
                user.is_active = user_data.is_active
            
            if user_data.mfa_enabled is not None:
                user.mfa_enabled = user_data.mfa_enabled
            
            user.updated_at = datetime.utcnow()
            
            self.db.commit()
            self.db.refresh(user)
            
            logger.info(f"Usuario actualizado: {user.username}")
            return user
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error actualizando usuario {user_id}: {e}")
            return None
    
    async def authenticate_user(self, username: str, password: str) -> Optional[User]:
        """
        Autenticar usuario con username/password.
        
        Args:
            username: Username o email del usuario
            password: Contraseña
            
        Returns:
            Usuario autenticado si las credenciales son válidas
        """
        try:
            # Buscar por username o email
            user = await self.get_user_by_username(username)
            if not user:
                user = await self.get_user_by_email(username)
            
            if not user or not user.is_active:
                return None
            
            # Verificar contraseña
            if not user.verify_password(password):
                return None
            
            # Actualizar último login
            await self.update_last_login(user.id)
            
            logger.info(f"Usuario autenticado: {user.username}")
            return user
            
        except Exception as e:
            logger.error(f"Error autenticando usuario {username}: {e}")
            return None
    
    async def create_user_session(
        self,
        user_id: int,
        session_token: str,
        expires_at: datetime,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> UserSession:
        """
        Crear nueva sesión de usuario.
        
        Args:
            user_id: ID del usuario
            session_token: Token de sesión
            expires_at: Fecha de expiración
            ip_address: IP del cliente
            user_agent: User agent del cliente
            
        Returns:
            Sesión creada
        """
        if not self.db:
            raise ValueError("Database session not available")
        
        try:
            # Generar refresh token
            refresh_token = secrets.token_urlsafe(32)
            
            session = UserSession(
                user_id=user_id,
                session_token=session_token,
                refresh_token=refresh_token,
                expires_at=expires_at,
                ip_address=ip_address,
                user_agent=user_agent,
                is_active=True
            )
            
            self.db.add(session)
            self.db.commit()
            self.db.refresh(session)
            
            logger.info(f"Sesión creada para usuario {user_id}")
            return session
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error creando sesión para usuario {user_id}: {e}")
            raise
    
    async def get_session_by_token(self, session_token: str) -> Optional[UserSession]:
        """
        Obtener sesión por token.
        
        Args:
            session_token: Token de sesión
            
        Returns:
            Sesión si existe
        """
        if not self.db:
            return None
        
        try:
            return self.db.query(UserSession).filter(
                UserSession.session_token == session_token
            ).first()
        except Exception as e:
            logger.error(f"Error obteniendo sesión por token: {e}")
            return None
    
    async def revoke_session(self, session_token: str) -> bool:
        """
        Revocar sesión específica.
        
        Args:
            session_token: Token de sesión a revocar
            
        Returns:
            True si se revocó exitosamente
        """
        if not self.db:
            return False
        
        try:
            session = await self.get_session_by_token(session_token)
            if session:
                session.is_active = False
                self.db.commit()
                logger.info(f"Sesión revocada: {session_token[:8]}...")
                return True
            return False
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error revocando sesión: {e}")
            return False
    
    async def revoke_all_user_sessions(self, user_id: int) -> int:
        """
        Revocar todas las sesiones de un usuario.
        
        Args:
            user_id: ID del usuario
            
        Returns:
            Número de sesiones revocadas
        """
        if not self.db:
            return 0
        
        try:
            sessions = self.db.query(UserSession).filter(
                and_(
                    UserSession.user_id == user_id,
                    UserSession.is_active == True
                )
            ).all()
            
            revoked_count = 0
            for session in sessions:
                session.is_active = False
                revoked_count += 1
            
            self.db.commit()
            logger.info(f"Revocadas {revoked_count} sesiones para usuario {user_id}")
            return revoked_count
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error revocando sesiones del usuario {user_id}: {e}")
            return 0
    
    async def cleanup_expired_sessions(self) -> int:
        """
        Limpiar sesiones expiradas.
        
        Returns:
            Número de sesiones limpiadas
        """
        if not self.db:
            return 0
        
        try:
            now = datetime.utcnow()
            expired_sessions = self.db.query(UserSession).filter(
                and_(
                    UserSession.expires_at < now,
                    UserSession.is_active == True
                )
            ).all()
            
            cleaned_count = 0
            for session in expired_sessions:
                session.is_active = False
                cleaned_count += 1
            
            self.db.commit()
            logger.info(f"Limpiadas {cleaned_count} sesiones expiradas")
            return cleaned_count
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error limpiando sesiones expiradas: {e}")
            return 0
    
    async def update_last_login(self, user_id: int):
        """
        Actualizar última fecha de login.
        
        Args:
            user_id: ID del usuario
        """
        if not self.db:
            return
        
        try:
            user = await self.get_user_by_id(user_id)
            if user:
                user.last_login = datetime.utcnow()
                self.db.commit()
        except Exception as e:
            logger.error(f"Error actualizando último login para usuario {user_id}: {e}")
    
    async def get_users_list(
        self,
        skip: int = 0,
        limit: int = 100,
        role: Optional[str] = None,
        is_active: Optional[bool] = None
    ) -> List[UserResponse]:
        """
        Obtener lista de usuarios con filtros.
        
        Args:
            skip: Número de usuarios a saltar
            limit: Límite de usuarios a retornar
            role: Filtrar por rol
            is_active: Filtrar por estado activo
            
        Returns:
            Lista de usuarios
        """
        if not self.db:
            return []
        
        try:
            query = self.db.query(User)
            
            if role:
                query = query.filter(User.role == role)
            
            if is_active is not None:
                query = query.filter(User.is_active == is_active)
            
            users = query.offset(skip).limit(limit).all()
            
            # Convertir a UserResponse con permisos
            user_responses = []
            for user in users:
                user_response = UserResponse.from_orm(user)
                user_response.permissions = user.get_permissions()
                user_responses.append(user_response)
            
            return user_responses
            
        except Exception as e:
            logger.error(f"Error obteniendo lista de usuarios: {e}")
            return []
    
    async def create_oauth_user(
        self,
        email: str,
        username: str,
        full_name: str,
        azure_object_id: Optional[str] = None,
        oauth_provider: str = "azure"
    ) -> User:
        """
        Crear usuario OAuth (sin contraseña).
        
        Args:
            email: Email del usuario
            username: Username
            full_name: Nombre completo
            azure_object_id: Object ID de Azure AD
            oauth_provider: Proveedor OAuth
            
        Returns:
            Usuario creado
        """
        if not self.db:
            raise ValueError("Database session not available")
        
        try:
            user = User(
                email=email,
                username=username,
                full_name=full_name,
                role=UserRole.READER,  # Rol por defecto para usuarios OAuth
                is_active=True,
                is_verified=True,  # Usuarios OAuth vienen pre-verificados
                azure_object_id=azure_object_id,
                oauth_provider=oauth_provider
            )
            
            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)
            
            logger.info(f"Usuario OAuth creado: {user.username} via {oauth_provider}")
            return user
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error creando usuario OAuth: {e}")
            raise

# Función factory para obtener servicio de usuario
def get_user_service(db_session: Session = None) -> UserService:
    """
    Obtener instancia del servicio de usuario.
    
    Args:
        db_session: Sesión de base de datos (opcional)
        
    Returns:
        Instancia del servicio de usuario
    """
    return UserService(db_session)