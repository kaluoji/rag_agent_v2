from typing import Optional, List
import logging
from datetime import datetime, timedelta
import redis
from redis.exceptions import RedisError, ConnectionError as RedisConnectionError

from app.core.config import settings

logger = logging.getLogger(__name__)

class TokenBlacklistService:
    """
    Servicio para manejar la blacklist de tokens JWT revocados en Redis.
    """
    
    def __init__(self):
        """Inicializar el servicio de blacklist."""
        self.redis_client = None
        self._initialize_redis()
    
    def _initialize_redis(self):
        """Inicializar la conexión a Redis."""
        # Verificar si Redis está configurado
        if not settings.REDIS_URL or settings.REDIS_URL == "":
            logger.warning("TokenBlacklistService: Redis not configured, using in-memory fallback")
            self.redis_client = None
            self._memory_blacklist = {}  # Fallback en memoria
            return
            
        try:
            self.redis_client = redis.Redis(
                host=settings.REDIS_URL.split("://")[1].split(":")[0] if "://" in settings.REDIS_URL else "localhost",
                port=int(settings.REDIS_URL.split(":")[-1]) if ":" in settings.REDIS_URL else 6379,
                password=settings.REDIS_PASSWORD,
                db=settings.REDIS_DB,
                decode_responses=True,
                socket_timeout=5,
                socket_connect_timeout=5,
                retry_on_timeout=True,
                health_check_interval=30
            )
            
            # Verificar conexión
            self.redis_client.ping()
            logger.info("TokenBlacklistService: Redis connection established")
            
        except Exception as e:
            logger.warning(f"TokenBlacklistService: Failed to connect to Redis, using in-memory fallback: {e}")
            self.redis_client = None
            self._memory_blacklist = {}  # Fallback en memoria
    
    def is_token_blacklisted(self, jti: str) -> bool:
        """
        Verificar si un token está en la blacklist.
        
        Args:
            jti: JWT ID del token
            
        Returns:
            True si el token está blacklisteado
        """
        if not self.redis_client:
            # Usar fallback en memoria
            if hasattr(self, '_memory_blacklist'):
                return jti in self._memory_blacklist
            return False
        
        try:
            key = f"blacklist:{jti}"
            result = self.redis_client.get(key)
            
            if result:
                logger.info(f"TokenBlacklistService: Token {jti} is blacklisted")
                return True
            
            return False
            
        except RedisError as e:
            logger.error(f"TokenBlacklistService: Redis error checking blacklist: {e}")
            return False
        except Exception as e:
            logger.error(f"TokenBlacklistService: Unexpected error checking blacklist: {e}")
            return False
    
    def blacklist_token(self, jti: str, expires_at: datetime, reason: str = "revoked") -> bool:
        """
        Agregar un token a la blacklist.
        
        Args:
            jti: JWT ID del token
            expires_at: Fecha de expiración del token
            reason: Razón de la revocación
            
        Returns:
            True si se agregó exitosamente
        """
        if not self.redis_client:
            # Usar fallback en memoria
            if hasattr(self, '_memory_blacklist'):
                self._memory_blacklist[jti] = {
                    "blacklisted_at": datetime.utcnow().isoformat(),
                    "expires_at": expires_at.isoformat(),
                    "reason": reason
                }
                logger.info(f"TokenBlacklistService: Token {jti} blacklisted in memory")
                return True
            logger.error("TokenBlacklistService: No Redis and no memory fallback available")
            return False
        
        try:
            key = f"blacklist:{jti}"
            
            # Calcular TTL basado en la expiración del token
            now = datetime.utcnow()
            ttl_seconds = max(int((expires_at - now).total_seconds()), 1)
            
            # Datos del token blacklisteado
            token_data = {
                "jti": jti,
                "blacklisted_at": now.isoformat(),
                "expires_at": expires_at.isoformat(),
                "reason": reason
            }
            
            # Almacenar en Redis con TTL
            self.redis_client.hset(key, mapping=token_data)
            self.redis_client.expire(key, ttl_seconds)
            
            logger.info(f"TokenBlacklistService: Token {jti} blacklisted for {ttl_seconds} seconds")
            return True
            
        except RedisError as e:
            logger.error(f"TokenBlacklistService: Redis error blacklisting token: {e}")
            return False
        except Exception as e:
            logger.error(f"TokenBlacklistService: Unexpected error blacklisting token: {e}")
            return False
    
    def blacklist_multiple_tokens(self, token_list: List[tuple]) -> int:
        """
        Agregar múltiples tokens a la blacklist en una operación batch.
        
        Args:
            token_list: Lista de tuplas (jti, expires_at, reason)
            
        Returns:
            Número de tokens blacklisteados exitosamente
        """
        if not self.redis_client or not token_list:
            return 0
        
        success_count = 0
        
        try:
            # Usar pipeline para operaciones batch
            pipe = self.redis_client.pipeline()
            
            for jti, expires_at, reason in token_list:
                key = f"blacklist:{jti}"
                now = datetime.utcnow()
                ttl_seconds = max(int((expires_at - now).total_seconds()), 1)
                
                token_data = {
                    "jti": jti,
                    "blacklisted_at": now.isoformat(),
                    "expires_at": expires_at.isoformat(),
                    "reason": reason
                }
                
                pipe.hset(key, mapping=token_data)
                pipe.expire(key, ttl_seconds)
            
            # Ejecutar todas las operaciones
            pipe.execute()
            success_count = len(token_list)
            
            logger.info(f"TokenBlacklistService: Blacklisted {success_count} tokens in batch")
            
        except RedisError as e:
            logger.error(f"TokenBlacklistService: Redis error in batch blacklist: {e}")
        except Exception as e:
            logger.error(f"TokenBlacklistService: Unexpected error in batch blacklist: {e}")
        
        return success_count
    
    def get_blacklisted_token_info(self, jti: str) -> Optional[dict]:
        """
        Obtener información sobre un token blacklisteado.
        
        Args:
            jti: JWT ID del token
            
        Returns:
            Información del token blacklisteado o None
        """
        if not self.redis_client:
            return None
        
        try:
            key = f"blacklist:{jti}"
            result = self.redis_client.hgetall(key)
            
            if result:
                return {
                    "jti": result.get("jti"),
                    "blacklisted_at": result.get("blacklisted_at"),
                    "expires_at": result.get("expires_at"),
                    "reason": result.get("reason")
                }
            
            return None
            
        except RedisError as e:
            logger.error(f"TokenBlacklistService: Redis error getting token info: {e}")
            return None
        except Exception as e:
            logger.error(f"TokenBlacklistService: Unexpected error getting token info: {e}")
            return None
    
    def cleanup_expired_tokens(self) -> int:
        """
        Limpiar tokens expirados de la blacklist (operación de mantenimiento).
        
        Returns:
            Número de tokens limpiados
        """
        if not self.redis_client:
            return 0
        
        try:
            # Buscar todas las keys de blacklist
            keys = self.redis_client.keys("blacklist:*")
            cleaned_count = 0
            
            for key in keys:
                # Verificar si la key existe (puede haber expirado)
                if not self.redis_client.exists(key):
                    cleaned_count += 1
            
            logger.info(f"TokenBlacklistService: Cleanup completed, {cleaned_count} expired tokens removed")
            return cleaned_count
            
        except RedisError as e:
            logger.error(f"TokenBlacklistService: Redis error during cleanup: {e}")
            return 0
        except Exception as e:
            logger.error(f"TokenBlacklistService: Unexpected error during cleanup: {e}")
            return 0
    
    def get_blacklist_stats(self) -> dict:
        """
        Obtener estadísticas de la blacklist.
        
        Returns:
            Diccionario con estadísticas
        """
        if not self.redis_client:
            return {"error": "Redis not available"}
        
        try:
            # Contar tokens en blacklist
            keys = self.redis_client.keys("blacklist:*")
            total_count = len(keys)
            
            # Obtener info de memoria de Redis
            memory_info = self.redis_client.info("memory")
            
            return {
                "total_blacklisted_tokens": total_count,
                "redis_memory_used": memory_info.get("used_memory_human", "unknown"),
                "redis_connected": True
            }
            
        except RedisError as e:
            logger.error(f"TokenBlacklistService: Redis error getting stats: {e}")
            return {"error": f"Redis error: {e}"}
        except Exception as e:
            logger.error(f"TokenBlacklistService: Unexpected error getting stats: {e}")
            return {"error": f"Unexpected error: {e}"}
    
    def health_check(self) -> dict:
        """
        Verificar el estado de salud del servicio.
        
        Returns:
            Diccionario con estado de salud
        """
        try:
            if not self.redis_client:
                return {
                    "status": "unhealthy",
                    "redis_connected": False,
                    "error": "Redis client not initialized"
                }
            
            # Verificar conexión con ping
            self.redis_client.ping()
            
            return {
                "status": "healthy",
                "redis_connected": True,
                "service": "TokenBlacklistService"
            }
            
        except RedisConnectionError:
            return {
                "status": "unhealthy",
                "redis_connected": False,
                "error": "Redis connection failed"
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "redis_connected": False,
                "error": f"Health check failed: {e}"
            }

# Instancia global del servicio
token_blacklist_service = TokenBlacklistService()