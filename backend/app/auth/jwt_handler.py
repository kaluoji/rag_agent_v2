from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import jwt
from jwt import PyJWTError
import secrets
import logging
from fastapi import HTTPException, status
from passlib.context import CryptContext

from app.core.config import settings
from app.auth.models import TokenData, User

logger = logging.getLogger(__name__)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

class JWTHandler:
    """Manejador de tokens JWT para autenticación."""
    
    def __init__(self):
        self.secret_key = settings.SECRET_KEY
        self.algorithm = settings.ALGORITHM
        self.access_token_expire_minutes = settings.ACCESS_TOKEN_EXPIRE_MINUTES
        self.refresh_token_expire_days = settings.REFRESH_TOKEN_EXPIRE_DAYS
    
    def create_access_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        """
        Crear token de acceso JWT.
        
        Args:
            data: Datos a incluir en el token
            expires_delta: Tiempo de expiración personalizado
            
        Returns:
            Token JWT codificado
        """
        to_encode = data.copy()
        
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=self.access_token_expire_minutes)
        
        to_encode.update({
            "exp": expire,
            "iat": datetime.utcnow(),
            "type": "access"
        })
        
        try:
            encoded_jwt = jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)
            logger.info(f"Token de acceso creado para usuario: {data.get('sub', 'unknown')}")
            return encoded_jwt
        except Exception as e:
            logger.error(f"Error creando token de acceso: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error creating access token"
            )
    
    def create_refresh_token(self, user_id: int, session_id: str) -> str:
        """
        Crear token de refresco.
        
        Args:
            user_id: ID del usuario
            session_id: ID de la sesión
            
        Returns:
            Token de refresco
        """
        expire = datetime.utcnow() + timedelta(days=self.refresh_token_expire_days)
        
        to_encode = {
            "sub": str(user_id),
            "session_id": session_id,
            "exp": expire,
            "iat": datetime.utcnow(),
            "type": "refresh",
            "jti": secrets.token_urlsafe(32)  # Unique token ID
        }
        
        try:
            encoded_jwt = jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)
            logger.info(f"Token de refresco creado para usuario: {user_id}")
            return encoded_jwt
        except Exception as e:
            logger.error(f"Error creando token de refresco: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error creating refresh token"
            )
    
    def verify_token(self, token: str, token_type: str = "access") -> TokenData:
        """
        Verificar y decodificar un token JWT.
        
        Args:
            token: Token JWT a verificar
            token_type: Tipo de token esperado ('access' o 'refresh')
            
        Returns:
            Datos decodificados del token
        """
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            
            # Verificar tipo de token
            if payload.get("type") != token_type:
                logger.warning(f"Token type mismatch. Expected: {token_type}, Got: {payload.get('type')}")
                raise credentials_exception
            
            # Verificar expiración
            exp = payload.get("exp")
            if exp is None or datetime.fromtimestamp(exp) < datetime.utcnow():
                logger.warning("Token expired")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token expired",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            
            user_id: str = payload.get("sub")
            if user_id is None:
                logger.warning("Token missing subject")
                raise credentials_exception
            
            # Extraer permisos/scopes si existen
            scopes = payload.get("scopes", [])
            username = payload.get("username")
            
            token_data = TokenData(
                user_id=int(user_id),
                username=username,
                scopes=scopes
            )
            
            logger.debug(f"Token verificado exitosamente para usuario: {user_id}")
            return token_data
            
        except PyJWTError as e:
            logger.warning(f"JWT decode error: {e}")
            raise credentials_exception
        except ValueError as e:
            logger.warning(f"Token validation error: {e}")
            raise credentials_exception
        except Exception as e:
            logger.error(f"Unexpected error verifying token: {e}")
            raise credentials_exception
    
    def create_user_tokens(self, user: User, session_id: str, scopes: Optional[list] = None) -> Dict[str, Any]:
        """
        Crear tokens completos para un usuario.
        
        Args:
            user: Usuario para el cual crear tokens
            session_id: ID de la sesión
            scopes: Permisos específicos (opcional)
            
        Returns:
            Diccionario con access_token, refresh_token y metadata
        """
        if scopes is None:
            scopes = [perm.value for perm in user.get_permissions()]
        
        # Datos para el access token
        access_token_data = {
            "sub": str(user.id),
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "scopes": scopes,
            "session_id": session_id
        }
        
        access_token = self.create_access_token(access_token_data)
        refresh_token = self.create_refresh_token(user.id, session_id)
        
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": self.access_token_expire_minutes * 60,
            "scope": " ".join(scopes)
        }
    
    def revoke_token(self, token: str) -> bool:
        """
        Revocar un token (implementación básica - en producción usar blacklist en Redis).
        
        Args:
            token: Token a revocar
            
        Returns:
            True si se revocó exitosamente
        """
        try:
            # En producción, agregar el token a una blacklist en Redis
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            jti = payload.get("jti")
            
            if jti:
                # TODO: Implementar blacklist en Redis
                # redis_client.set(f"blacklist:{jti}", "revoked", ex=token_lifetime)
                logger.info(f"Token revocado: {jti}")
                return True
            
            return False
        except Exception as e:
            logger.error(f"Error revocando token: {e}")
            return False
    
    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verificar contraseña."""
        return pwd_context.verify(plain_password, hashed_password)
    
    def hash_password(self, password: str) -> str:
        """Hashear contraseña."""
        return pwd_context.hash(password)

# Instancia global del manejador JWT
jwt_handler = JWTHandler()