from datetime import datetime, timedelta
from typing import Optional, List
from enum import Enum
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from passlib.context import CryptContext

Base = declarative_base()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

class UserRole(str, Enum):
    """Roles de usuario en el sistema."""
    ADMIN = "admin"
    ANALYST = "analyst"
    READER = "reader"
    GUEST = "guest"

class Permission(str, Enum):
    """Permisos específicos en el sistema."""
    # Consultas
    READ_QUERIES = "read:queries"
    CREATE_QUERIES = "create:queries"
    
    # Reportes
    READ_REPORTS = "read:reports"
    CREATE_REPORTS = "create:reports"
    DELETE_REPORTS = "delete:reports"
    
    # Administración
    MANAGE_USERS = "manage:users"
    MANAGE_SYSTEM = "manage:system"
    VIEW_AUDIT_LOGS = "view:audit_logs"
    
    # Documentos
    UPLOAD_DOCUMENTS = "upload:documents"
    DELETE_DOCUMENTS = "delete:documents"
    
    # Webhooks
    WEBHOOK_VIEW = "view:webhooks"
    WEBHOOK_MANAGE = "manage:webhooks"

# Mapeo de roles a permisos
ROLE_PERMISSIONS = {
    UserRole.ADMIN: [
        Permission.READ_QUERIES, Permission.CREATE_QUERIES,
        Permission.READ_REPORTS, Permission.CREATE_REPORTS, Permission.DELETE_REPORTS,
        Permission.MANAGE_USERS, Permission.MANAGE_SYSTEM, Permission.VIEW_AUDIT_LOGS,
        Permission.UPLOAD_DOCUMENTS, Permission.DELETE_DOCUMENTS,
        Permission.WEBHOOK_VIEW, Permission.WEBHOOK_MANAGE
    ],
    UserRole.ANALYST: [
        Permission.READ_QUERIES, Permission.CREATE_QUERIES,
        Permission.READ_REPORTS, Permission.CREATE_REPORTS,
        Permission.UPLOAD_DOCUMENTS
    ],
    UserRole.READER: [
        Permission.READ_QUERIES, Permission.READ_REPORTS
    ],
    UserRole.GUEST: [
        Permission.READ_QUERIES
    ]
}

class User(Base):
    """Modelo de usuario en base de datos."""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, nullable=False)
    hashed_password = Column(String, nullable=True)  # Nullable para OAuth users
    role = Column(String, default=UserRole.READER)
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    
    # OAuth fields
    azure_object_id = Column(String, unique=True, nullable=True)
    oauth_provider = Column(String, nullable=True)
    
    # MFA
    mfa_enabled = Column(Boolean, default=False)
    mfa_secret = Column(String, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)
    
    # Relationships
    sessions = relationship("UserSession", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")
    
    def verify_password(self, password: str) -> bool:
        """Verificar contraseña."""
        if not self.hashed_password:
            return False
        return pwd_context.verify(password, self.hashed_password)
    
    def set_password(self, password: str):
        """Establecer contraseña hasheada."""
        self.hashed_password = pwd_context.hash(password)
    
    def has_permission(self, permission: Permission) -> bool:
        """Verificar si el usuario tiene un permiso específico."""
        user_role = UserRole(self.role)
        return permission in ROLE_PERMISSIONS.get(user_role, [])
    
    def get_permissions(self) -> List[Permission]:
        """Obtener todos los permisos del usuario."""
        user_role = UserRole(self.role)
        return ROLE_PERMISSIONS.get(user_role, [])

class UserSession(Base):
    """Sesiones activas de usuario."""
    __tablename__ = "user_sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    session_token = Column(String, unique=True, nullable=False)
    refresh_token = Column(String, unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=True)
    
    # Session metadata
    ip_address = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    device_info = Column(JSON, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    last_activity = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="sessions")

class AuditLog(Base):
    """Registro de auditoría."""
    __tablename__ = "audit_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String, nullable=False)
    resource = Column(String, nullable=False)
    details = Column(JSON, nullable=True)
    
    # Request info
    ip_address = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    endpoint = Column(String, nullable=True)
    method = Column(String, nullable=True)
    
    # Result
    success = Column(Boolean, nullable=False)
    error_message = Column(Text, nullable=True)
    
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    
    # Relationships
    user = relationship("User", back_populates="audit_logs")

# Pydantic models para API
class UserBase(BaseModel):
    email: EmailStr
    username: str
    full_name: str
    role: UserRole = UserRole.READER
    is_active: bool = True

class UserCreate(UserBase):
    password: Optional[str] = None
    
class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None
    mfa_enabled: Optional[bool] = None

class UserInDB(UserBase):
    id: int
    is_verified: bool
    mfa_enabled: bool
    azure_object_id: Optional[str]
    oauth_provider: Optional[str]
    created_at: datetime
    last_login: Optional[datetime]
    
    class Config:
        from_attributes = True

class UserResponse(UserInDB):
    permissions: List[Permission]

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse

class TokenData(BaseModel):
    user_id: Optional[int] = None
    username: Optional[str] = None
    scopes: List[str] = []

class LoginRequest(BaseModel):
    username: str
    password: str
    remember_me: bool = False

class RefreshTokenRequest(BaseModel):
    refresh_token: str

class AzureLoginRequest(BaseModel):
    authorization_code: str
    redirect_uri: str

class PasswordResetRequest(BaseModel):
    email: EmailStr

class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8)

class MFASetupResponse(BaseModel):
    secret: str
    qr_code_url: str
    backup_codes: List[str]

class MFAVerifyRequest(BaseModel):
    code: str

class AuditLogResponse(BaseModel):
    id: int
    user_id: Optional[int]
    action: str
    resource: str
    details: Optional[dict]
    ip_address: Optional[str]
    endpoint: Optional[str]
    method: Optional[str]
    success: bool
    error_message: Optional[str]
    timestamp: datetime
    
    class Config:
        from_attributes = True