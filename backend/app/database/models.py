# Database models for RAG Agent v2
from datetime import datetime
from typing import Optional
from sqlalchemy import (
    Boolean, Column, DateTime, Integer, String, Text, JSON,
    ForeignKey, Index, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .base import Base


class User(Base):
    """User model for authentication and authorization"""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    username = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    
    # Status and permissions
    is_active = Column(Boolean, default=True, nullable=False)
    is_superuser = Column(Boolean, default=False, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_login = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    documents = relationship("Document", back_populates="owner", cascade="all, delete-orphan")
    queries = relationship("QueryHistory", back_populates="user", cascade="all, delete-orphan")
    api_keys = relationship("APIKey", back_populates="user", cascade="all, delete-orphan")

    # Indexes
    __table_args__ = (
        Index('idx_users_email_active', 'email', 'is_active'),
        Index('idx_users_created_at', 'created_at'),
    )


class APIKey(Base):
    """API keys for programmatic access"""
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(100), nullable=False)
    key_hash = Column(String(255), unique=True, nullable=False, index=True)
    
    # Permissions and status
    is_active = Column(Boolean, default=True, nullable=False)
    permissions = Column(JSON, default=dict, nullable=False)
    
    # Usage tracking
    last_used = Column(DateTime(timezone=True), nullable=True)
    usage_count = Column(Integer, default=0, nullable=False)
    
    # Expiration
    expires_at = Column(DateTime(timezone=True), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="api_keys")

    # Indexes
    __table_args__ = (
        Index('idx_api_keys_user_active', 'user_id', 'is_active'),
        Index('idx_api_keys_expires_at', 'expires_at'),
    )


class Document(Base):
    """Document storage and metadata"""
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Document metadata
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, nullable=False)
    mime_type = Column(String(100), nullable=False)
    
    # Content metadata
    title = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    content_hash = Column(String(64), nullable=False, index=True)  # SHA-256
    
    # Processing status
    processing_status = Column(String(50), default="pending", nullable=False, index=True)
    processing_error = Column(Text, nullable=True)
    
    # Vector embeddings metadata
    embedding_model = Column(String(100), nullable=True)
    chunk_count = Column(Integer, default=0, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    owner = relationship("User", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")

    # Indexes and constraints
    __table_args__ = (
        Index('idx_documents_owner_status', 'owner_id', 'processing_status'),
        Index('idx_documents_created_at', 'created_at'),
        Index('idx_documents_content_hash', 'content_hash'),
    )


class DocumentChunk(Base):
    """Document chunks for vector embeddings"""
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    
    # Chunk metadata
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    content_length = Column(Integer, nullable=False)
    
    # Vector metadata
    embedding_id = Column(String(100), nullable=True, index=True)  # Reference to vector DB
    embedding_model = Column(String(100), nullable=False)
    
    # Context metadata
    page_number = Column(Integer, nullable=True)
    section_title = Column(String(500), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    document = relationship("Document", back_populates="chunks")

    # Indexes and constraints
    __table_args__ = (
        Index('idx_chunks_document_index', 'document_id', 'chunk_index'),
        Index('idx_chunks_embedding_model', 'embedding_model'),
        UniqueConstraint('document_id', 'chunk_index', name='uq_document_chunk_index'),
    )


class QueryHistory(Base):
    """Query history and analytics"""
    __tablename__ = "query_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # Nullable for anonymous queries
    
    # Query details
    query_text = Column(Text, nullable=False)
    query_hash = Column(String(64), nullable=False, index=True)  # For deduplication
    
    # Response details
    response_text = Column(Text, nullable=True)
    response_time_ms = Column(Integer, nullable=True)
    
    # Context and metadata
    context_documents = Column(JSON, default=list, nullable=False)
    embedding_model = Column(String(100), nullable=False)
    llm_model = Column(String(100), nullable=False)
    
    # Quality metrics
    relevance_score = Column(Integer, nullable=True)  # User feedback 1-5
    feedback_text = Column(Text, nullable=True)
    
    # Session tracking
    session_id = Column(String(100), nullable=True, index=True)
    ip_address = Column(String(45), nullable=True)  # IPv6 support
    user_agent = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="queries")

    # Indexes
    __table_args__ = (
        Index('idx_queries_user_created', 'user_id', 'created_at'),
        Index('idx_queries_session', 'session_id', 'created_at'),
        Index('idx_queries_created_at', 'created_at'),
        Index('idx_queries_hash', 'query_hash'),
    )


class SystemConfig(Base):
    """System configuration storage"""
    __tablename__ = "system_config"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, nullable=False, index=True)
    value = Column(JSON, nullable=False)
    description = Column(String(500), nullable=True)
    
    # Metadata
    is_sensitive = Column(Boolean, default=False, nullable=False)
    category = Column(String(50), nullable=False, index=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Indexes
    __table_args__ = (
        Index('idx_config_category', 'category'),
    )


class AuditLog(Base):
    """Audit log for security and compliance"""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    # Event details
    event_type = Column(String(100), nullable=False, index=True)
    event_category = Column(String(50), nullable=False, index=True)
    description = Column(String(500), nullable=False)
    
    # Context
    resource_type = Column(String(100), nullable=True)
    resource_id = Column(String(100), nullable=True)
    metadata = Column(JSON, default=dict, nullable=False)
    
    # Request details
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    endpoint = Column(String(200), nullable=True)
    method = Column(String(10), nullable=True)
    
    # Result
    success = Column(Boolean, nullable=False)
    error_message = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    # Relationships
    user = relationship("User")

    # Indexes
    __table_args__ = (
        Index('idx_audit_user_created', 'user_id', 'created_at'),
        Index('idx_audit_event_type', 'event_type', 'created_at'),
        Index('idx_audit_category', 'event_category', 'created_at'),
        Index('idx_audit_resource', 'resource_type', 'resource_id'),
        Index('idx_audit_created_at', 'created_at'),
    )