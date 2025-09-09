import os
import logging
import secrets
from pathlib import Path
from typing import List, Optional
from pydantic import Field, validator
from pydantic_settings import BaseSettings

# Create a logger for this module
logger = logging.getLogger(__name__)

# Calcula BASE_DIR para apuntar a la raíz del proyecto (rag_agent)
BASE_DIR = Path(__file__).resolve().parent.parent.parent

class Settings(BaseSettings):
    # Environment
    ENVIRONMENT: str = Field(default="development", description="Environment: development, staging, production, testing")
    DEBUG: bool = Field(default=True, description="Debug mode")
    
    # AI/ML Configuration
    llm_model: str = Field(default="gpt-4-turbo", description="LLM model for agents")
    tokenizer_model: str = Field(default="gpt-4o-mini", description="Tokenizer model")
    embedding_model: str = Field(default="text-embedding-3-small", description="Embedding model")
    
    # External API Keys (REQUIRED)
    openai_api_key: str = Field(description="OpenAI API key", alias="OPENAI_API_KEY")
    
    # Database Configuration (REQUIRED)
    supabase_url: str = Field(description="Supabase URL", alias="SUPABASE_URL")
    supabase_key: str = Field(description="Supabase anon key", alias="SUPABASE_KEY")
    supabase_service_key: str = Field(description="Supabase service key", alias="SUPABASE_SERVICE_KEY")
    
    # Application Configuration
    PROJECT_NAME: str = Field(default="RAG Agent API", description="Project name")
    PROJECT_DESCRIPTION: str = Field(
        default="API para análisis de normativas, riesgos y controles de entidad",
        description="Project description"
    )
    VERSION: str = Field(default="1.0.0", description="API version")
    API_V1_STR: str = Field(default="/api", description="API prefix")
    
    # Security Configuration
    SECRET_KEY: str = Field(description="JWT secret key")
    ALGORITHM: str = Field(default="HS256", description="JWT algorithm")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, description="Access token expiration")
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, description="Refresh token expiration")
    
    # CORS Configuration
    CORS_ORIGINS: List[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:5173", "http://127.0.0.1:8000", "http://localhost:8000"],
        description="CORS allowed origins"
    )
    
    # OAuth 2.0 / Azure AD
    AZURE_CLIENT_ID: Optional[str] = Field(default=None, description="Azure AD client ID")
    AZURE_CLIENT_SECRET: Optional[str] = Field(default=None, description="Azure AD client secret")
    AZURE_TENANT_ID: Optional[str] = Field(default=None, description="Azure AD tenant ID")
    AZURE_AUTHORITY: str = Field(default="https://login.microsoftonline.com", description="Azure AD authority")
    
    # Rate Limiting
    RATE_LIMIT_REQUESTS: int = Field(default=100, description="Rate limit requests per window")
    RATE_LIMIT_WINDOW: int = Field(default=3600, description="Rate limit window in seconds")
    
    # Redis Configuration
    REDIS_URL: str = Field(default="redis://localhost:6379", description="Redis URL")
    REDIS_PASSWORD: Optional[str] = Field(default=None, description="Redis password")
    REDIS_DB: int = Field(default=0, description="Redis database number")
    
    # Audit and Logging
    ENABLE_AUDIT_LOGGING: bool = Field(default=True, description="Enable audit logging")
    AUDIT_LOG_LEVEL: str = Field(default="INFO", description="Audit log level")
    LOG_LEVEL: str = Field(default="INFO", description="General log level")
    
    # File Storage
    REPORTS_DIR: str = Field(default="", description="Reports directory")
    TEMPLATES_DIR: str = Field(default="", description="Templates directory")
    STATIC_DIR: str = Field(default="", description="Static files directory")
    UPLOAD_DIR: str = Field(default="", description="Upload directory")
    
    # Processing Limits
    MAX_REPORT_GENERATION_TIME: int = Field(default=300, description="Max report generation time")
    MAX_FILE_SIZE: int = Field(default=50 * 1024 * 1024, description="Max file size in bytes (50MB)")
    MAX_QUERY_LENGTH: int = Field(default=10000, description="Max query length")
    
    # Security Settings
    BCRYPT_ROUNDS: int = Field(default=12, description="Bcrypt rounds for password hashing")
    SESSION_TIMEOUT: int = Field(default=3600, description="Session timeout in seconds")
    MAX_LOGIN_ATTEMPTS: int = Field(default=5, description="Max login attempts before lockout")
    LOCKOUT_DURATION: int = Field(default=900, description="Lockout duration in seconds")
    
    # Database Pool Settings
    DB_POOL_SIZE: int = Field(default=10, description="Database pool size")
    DB_MAX_OVERFLOW: int = Field(default=20, description="Database max overflow")
    
    # Monitoring and Health
    HEALTH_CHECK_INTERVAL: int = Field(default=30, description="Health check interval")
    METRICS_ENABLED: bool = Field(default=True, description="Enable metrics collection")

    @validator("DEBUG")
    def validate_debug(cls, v, values):
        if values.get("ENVIRONMENT") == "production" and v is True:
            raise ValueError("DEBUG must be False in production")
        return v
    
    
    @validator("SECRET_KEY", pre=True)
    def validate_secret_key(cls, v):
        if not v:
            # Generate a secure random key if not provided
            return secrets.token_urlsafe(32)
        if v == "your-super-secret-key-change-in-production":
            raise ValueError("SECRET_KEY must be changed from default value")
        if len(v) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long")
        return v
    
    @validator("ENVIRONMENT")
    def validate_environment(cls, v):
        allowed_envs = ["development", "staging", "production", "testing"]
        if v not in allowed_envs:
            raise ValueError(f"ENVIRONMENT must be one of {allowed_envs}")
        return v
    
    @validator("CORS_ORIGINS", pre=True)
    def validate_cors_origins(cls, v, values):
        if isinstance(v, str):
            v = [origin.strip() for origin in v.split(",")]
        
        # In production, ensure no localhost origins
        if values.get("ENVIRONMENT") == "production":
            localhost_origins = [origin for origin in v if "localhost" in origin or "127.0.0.1" in origin]
            if localhost_origins:
                raise ValueError(f"Localhost origins not allowed in production: {localhost_origins}")
        
        return v
    
    @validator("openai_api_key")
    def validate_openai_key(cls, v):
        if not v or not v.startswith("sk-"):
            raise ValueError("Invalid OpenAI API key format")
        return v
    
    @validator("supabase_url")
    def validate_supabase_url(cls, v):
        if not v or not v.startswith("https://"):
            raise ValueError("Supabase URL must start with https://")
        return v
    
    @validator("LOG_LEVEL")
    def validate_log_level(cls, v):
        allowed_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in allowed_levels:
            raise ValueError(f"LOG_LEVEL must be one of {allowed_levels}")
        return v.upper()
    
    class Config:
        env_file = os.path.join(BASE_DIR, ".env")
        env_file_encoding = "utf-8"
        case_sensitive = True
        validate_assignment = True
        populate_by_name = True
    
    def __init__(self, **data):
        super().__init__(**data)
        
        # Set default directories based on BASE_DIR
        if not self.REPORTS_DIR:
            self.REPORTS_DIR = os.path.join(BASE_DIR, "output", "reports")
        if not self.TEMPLATES_DIR:
            self.TEMPLATES_DIR = os.path.join(BASE_DIR, "agents", "templates")
        if not self.STATIC_DIR:
            self.STATIC_DIR = os.path.join(BASE_DIR, "static")
        if not self.UPLOAD_DIR:
            self.UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
        
        # Create directories if they don't exist
        for directory in [self.REPORTS_DIR, self.TEMPLATES_DIR, self.STATIC_DIR, self.UPLOAD_DIR]:
            os.makedirs(directory, exist_ok=True)
        
        # Log configuration status (avoid logging sensitive data)
        logger.info(f"Environment: {self.ENVIRONMENT}")
        logger.info(f"Debug mode: {self.DEBUG}")
        logger.info(f"OpenAI API configured: {'Yes' if self.openai_api_key else 'No'}")
        logger.info(f"Supabase configured: {'Yes' if self.supabase_url and self.supabase_key else 'No'}")
        logger.info(f"Redis configured: {'Yes' if self.REDIS_URL else 'No'}")
        logger.info(f"Azure AD configured: {'Yes' if all([self.AZURE_CLIENT_ID, self.AZURE_CLIENT_SECRET, self.AZURE_TENANT_ID]) else 'No'}")
        
        # Validate production requirements
        if self.ENVIRONMENT == "production":
            self._validate_production_config()
    
    def _validate_production_config(self):
        """Validate production-specific configuration requirements"""
        production_errors = []
        
        # Required for production
        if self.DEBUG:
            production_errors.append("DEBUG must be False in production")
        
        if not self.REDIS_URL or "localhost" in self.REDIS_URL:
            production_errors.append("Production Redis URL must be configured")
        
        if self.LOG_LEVEL == "DEBUG":
            production_errors.append("LOG_LEVEL should not be DEBUG in production")
        
        if production_errors:
            raise ValueError(f"Production configuration errors: {', '.join(production_errors)}")
    
    def is_production(self) -> bool:
        """Check if running in production environment"""
        return self.ENVIRONMENT == "production"
    
    def is_development(self) -> bool:
        """Check if running in development environment"""
        return self.ENVIRONMENT == "development"
    
    def get_redis_config(self) -> dict:
        """Get Redis configuration"""
        return {
            "url": self.REDIS_URL,
            "password": self.REDIS_PASSWORD,
            "db": self.REDIS_DB
        }

def _create_settings():
    """Create settings instance with proper error handling for tests."""
    try:
        return Settings()
    except Exception as e:
        # In test mode, create a minimal settings object if validation fails
        if os.environ.get("TESTING") == "true":
            # Import here to avoid circular imports
            from unittest.mock import MagicMock
            mock_settings = MagicMock()
            
            # Set basic required attributes
            mock_settings.ENVIRONMENT = "testing"
            mock_settings.DEBUG = True
            mock_settings.TESTING = True
            mock_settings.PROJECT_NAME = "RAG Agent API Test"
            mock_settings.PROJECT_DESCRIPTION = "Test API"
            mock_settings.VERSION = "1.0.0"
            mock_settings.CORS_ORIGINS = ["http://localhost:3000"]
            mock_settings.REPORTS_DIR = "./test_reports"
            mock_settings.STATIC_DIR = "./test_static"
            
            # Properties for environment checks
            mock_settings.is_production = False
            mock_settings.is_development = False
            mock_settings.is_testing = True
            
            return mock_settings
        else:
            raise e

# Create settings instance
settings = _create_settings()