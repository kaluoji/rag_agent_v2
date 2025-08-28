"""
Secure secrets management for the RAG Agent application.
Integrates with existing configuration patterns while adding encryption and caching.
"""

import os
import json
import logging
from typing import Optional, Dict, Any, Union
from datetime import datetime, timedelta
from pathlib import Path
import hashlib
import base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import redis
from cachetools import TTLCache
import threading

from app.core.config import settings

logger = logging.getLogger(__name__)


class SecureSecretsManager:
    """
    Professional secrets manager that integrates with existing settings.
    Provides encryption, caching, and rotation capabilities while maintaining
    compatibility with the current configuration system.
    """
    
    def __init__(self):
        self._cache = TTLCache(maxsize=100, ttl=300)  # 5-minute TTL
        self._cache_lock = threading.Lock()
        self._redis_client = self._init_redis()
        self._encryption_key = self._derive_encryption_key()
        self._cipher = Fernet(self._encryption_key)
        
        # Track secret access for auditing
        self._access_log = []
        self._max_access_log = 1000
        
    def _init_redis(self) -> Optional[redis.Redis]:
        """Initialize Redis client for distributed caching"""
        try:
            if settings.REDIS_URL and settings.REDIS_URL != "":
                client = redis.from_url(
                    settings.REDIS_URL,
                    password=settings.REDIS_PASSWORD,
                    db=settings.REDIS_DB,
                    decode_responses=True
                )
                client.ping()
                logger.info("Redis client initialized for secrets caching")
                return client
        except Exception as e:
            logger.warning(f"Redis not available for secrets caching: {e}")
        return None
    
    def _derive_encryption_key(self) -> bytes:
        """Derive encryption key from SECRET_KEY"""
        password = settings.SECRET_KEY.encode()
        salt = b'rag_agent_secrets_salt_v1'  # Static salt for consistency
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        return base64.urlsafe_b64encode(kdf.derive(password))
    
    def get_secret(self, secret_name: str, fallback_env: Optional[str] = None) -> Optional[str]:
        """
        Get a secret value with caching and fallback to environment variables.
        Maintains compatibility with existing settings access patterns.
        
        Args:
            secret_name: Name of the secret (e.g., 'openai_api_key')
            fallback_env: Environment variable name to check if secret not found
            
        Returns:
            Decrypted secret value or None
        """
        try:
            # Check local cache first
            with self._cache_lock:
                cached_value = self._cache.get(secret_name)
                if cached_value is not None:
                    self._log_access(secret_name, "cache_hit")
                    return cached_value
            
            # Check Redis cache
            if self._redis_client:
                try:
                    redis_key = f"secret:{secret_name}"
                    encrypted_value = self._redis_client.get(redis_key)
                    if encrypted_value:
                        decrypted_value = self._decrypt_secret(encrypted_value)
                        # Update local cache
                        with self._cache_lock:
                            self._cache[secret_name] = decrypted_value
                        self._log_access(secret_name, "redis_hit")
                        return decrypted_value
                except Exception as e:
                    logger.error(f"Redis error retrieving secret {secret_name}: {e}")
            
            # Fallback to environment variable (existing pattern)
            env_value = None
            if fallback_env:
                env_value = os.getenv(fallback_env)
            elif hasattr(settings, secret_name):
                env_value = getattr(settings, secret_name)
            
            if env_value:
                # Cache the environment value
                self._cache_secret(secret_name, env_value, ttl=300)  # 5 minutes
                self._log_access(secret_name, "env_fallback")
                return env_value
            
            self._log_access(secret_name, "not_found")
            return None
            
        except Exception as e:
            logger.error(f"Error retrieving secret {secret_name}: {e}")
            return None
    
    def set_secret(self, secret_name: str, secret_value: str, ttl: int = 3600) -> bool:
        """
        Store an encrypted secret with TTL.
        
        Args:
            secret_name: Name of the secret
            secret_value: Plain text secret value
            ttl: Time to live in seconds
            
        Returns:
            True if stored successfully
        """
        try:
            encrypted_value = self._encrypt_secret(secret_value)
            
            # Store in Redis with TTL
            if self._redis_client:
                redis_key = f"secret:{secret_name}"
                success = self._redis_client.setex(redis_key, ttl, encrypted_value)
                if success:
                    # Update local cache
                    with self._cache_lock:
                        self._cache[secret_name] = secret_value
                    self._log_access(secret_name, "stored")
                    logger.info(f"Secret {secret_name} stored successfully")
                    return True
            
            # Fallback to local cache only
            with self._cache_lock:
                self._cache[secret_name] = secret_value
            self._log_access(secret_name, "stored_local")
            return True
            
        except Exception as e:
            logger.error(f"Error storing secret {secret_name}: {e}")
            return False
    
    def rotate_secret(self, secret_name: str, new_value: str) -> bool:
        """
        Rotate a secret by storing the new value and invalidating caches.
        
        Args:
            secret_name: Name of the secret to rotate
            new_value: New secret value
            
        Returns:
            True if rotation successful
        """
        try:
            # Store new value
            if self.set_secret(secret_name, new_value, ttl=3600):
                # Clear old cached values
                self._invalidate_secret(secret_name)
                self._log_access(secret_name, "rotated")
                logger.info(f"Secret {secret_name} rotated successfully")
                return True
            return False
        except Exception as e:
            logger.error(f"Error rotating secret {secret_name}: {e}")
            return False
    
    def _cache_secret(self, secret_name: str, secret_value: str, ttl: int = 300):
        """Cache secret in both local and Redis"""
        with self._cache_lock:
            self._cache[secret_name] = secret_value
        
        if self._redis_client:
            try:
                redis_key = f"secret:{secret_name}"
                encrypted_value = self._encrypt_secret(secret_value)
                self._redis_client.setex(redis_key, ttl, encrypted_value)
            except Exception as e:
                logger.error(f"Error caching secret in Redis: {e}")
    
    def _invalidate_secret(self, secret_name: str):
        """Remove secret from all caches"""
        with self._cache_lock:
            self._cache.pop(secret_name, None)
        
        if self._redis_client:
            try:
                redis_key = f"secret:{secret_name}"
                self._redis_client.delete(redis_key)
            except Exception as e:
                logger.error(f"Error invalidating secret in Redis: {e}")
    
    def _encrypt_secret(self, secret_value: str) -> str:
        """Encrypt a secret value"""
        return self._cipher.encrypt(secret_value.encode()).decode()
    
    def _decrypt_secret(self, encrypted_value: str) -> str:
        """Decrypt a secret value"""
        return self._cipher.decrypt(encrypted_value.encode()).decode()
    
    def _log_access(self, secret_name: str, access_type: str):
        """Log secret access for auditing"""
        access_entry = {
            'timestamp': datetime.utcnow().isoformat(),
            'secret_name': secret_name,
            'access_type': access_type,
            'thread_id': threading.current_thread().ident
        }
        
        self._access_log.append(access_entry)
        
        # Trim log if too large
        if len(self._access_log) > self._max_access_log:
            self._access_log = self._access_log[-self._max_access_log//2:]
    
    def get_access_log(self, limit: int = 100) -> list:
        """Get recent secret access log for auditing"""
        return self._access_log[-limit:]
    
    def health_check(self) -> Dict[str, Any]:
        """Check the health of the secrets manager"""
        status = {
            'status': 'healthy',
            'local_cache_size': len(self._cache),
            'redis_available': self._redis_client is not None,
            'recent_accesses': len(self._access_log)
        }
        
        if self._redis_client:
            try:
                self._redis_client.ping()
                status['redis_connection'] = 'healthy'
            except:
                status['redis_connection'] = 'unhealthy'
                status['status'] = 'degraded'
        
        return status


class SecureSettingsProxy:
    """
    Proxy for settings that integrates with SecureSecretsManager.
    Provides a drop-in replacement for sensitive settings access.
    """
    
    def __init__(self, secrets_manager: SecureSecretsManager):
        self._secrets = secrets_manager
        self._original_settings = settings
    
    def __getattr__(self, name: str) -> Any:
        # List of sensitive attributes that should use secrets manager
        sensitive_attrs = {
            'openai_api_key': 'OPENAI_API_KEY',
            'supabase_key': 'SUPABASE_KEY', 
            'supabase_service_key': 'SUPABASE_SERVICE_KEY',
            'SECRET_KEY': 'SECRET_KEY',
            'REDIS_PASSWORD': 'REDIS_PASSWORD',
            'AZURE_CLIENT_SECRET': 'AZURE_CLIENT_SECRET'
        }
        
        if name in sensitive_attrs:
            # Try to get from secrets manager first
            secret_value = self._secrets.get_secret(name, sensitive_attrs[name])
            if secret_value:
                return secret_value
        
        # Fall back to original settings
        return getattr(self._original_settings, name)
    
    def get_secret(self, secret_name: str, fallback_env: Optional[str] = None) -> Optional[str]:
        """Direct access to secrets manager"""
        return self._secrets.get_secret(secret_name, fallback_env)


# Global instances
_secrets_manager = SecureSecretsManager()
secure_settings = SecureSettingsProxy(_secrets_manager)

# Convenience functions for backward compatibility
def get_secret(secret_name: str, fallback_env: Optional[str] = None) -> Optional[str]:
    """Get a secret value with fallback to environment"""
    return _secrets_manager.get_secret(secret_name, fallback_env)

def set_secret(secret_name: str, secret_value: str, ttl: int = 3600) -> bool:
    """Store an encrypted secret"""
    return _secrets_manager.set_secret(secret_name, secret_value, ttl)

def rotate_secret(secret_name: str, new_value: str) -> bool:
    """Rotate a secret"""
    return _secrets_manager.rotate_secret(secret_name, new_value)

def get_secrets_health() -> Dict[str, Any]:
    """Get secrets manager health status"""
    return _secrets_manager.health_check()