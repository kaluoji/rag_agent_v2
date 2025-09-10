"""
Comprehensive test fixtures and mocking strategies for RAG Agent testing
Provides standardized fixtures for all external dependencies and test scenarios.
"""

import pytest
import asyncio
import json
import time
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional, Generator
from unittest.mock import MagicMock, AsyncMock, Mock, patch
import redis
from fastapi.testclient import TestClient
from fastapi import FastAPI
import httpx


class MockRedisClient:
    """Comprehensive Redis mock that simulates real Redis behavior."""
    
    def __init__(self):
        self.data = {}
        self.expirations = {}
        self.pipelines = []
        self.connection_healthy = True
        self.operation_latency = 0.001  # 1ms default latency
    
    def ping(self):
        """Simulate ping operation."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        time.sleep(self.operation_latency)
        return True
    
    def get(self, key):
        """Get value from Redis."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        if key in self.expirations and time.time() > self.expirations[key]:
            del self.data[key]
            del self.expirations[key]
            return None
        
        return self.data.get(key)
    
    def set(self, key, value, ex=None):
        """Set value in Redis."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        self.data[key] = value
        
        if ex:
            self.expirations[key] = time.time() + ex
        
        return True
    
    def delete(self, *keys):
        """Delete keys from Redis."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        count = 0
        
        for key in keys:
            if key in self.data:
                del self.data[key]
                if key in self.expirations:
                    del self.expirations[key]
                count += 1
        
        return count
    
    def exists(self, key):
        """Check if key exists."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        if key in self.expirations and time.time() > self.expirations[key]:
            del self.data[key]
            del self.expirations[key]
            return 0
        
        return 1 if key in self.data else 0
    
    def expire(self, key, seconds):
        """Set expiration for key."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        if key in self.data:
            self.expirations[key] = time.time() + seconds
            return True
        
        return False
    
    def ttl(self, key):
        """Get TTL for key."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        if key not in self.data:
            return -2
        
        if key not in self.expirations:
            return -1
        
        remaining = self.expirations[key] - time.time()
        return max(0, int(remaining))
    
    def hset(self, name, key=None, value=None, mapping=None):
        """Set hash field."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        if name not in self.data:
            self.data[name] = {}
        
        if mapping:
            self.data[name].update(mapping)
            return len(mapping)
        elif key and value:
            self.data[name][key] = value
            return 1
        
        return 0
    
    def hget(self, name, key):
        """Get hash field."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        if name in self.data and isinstance(self.data[name], dict):
            return self.data[name].get(key)
        
        return None
    
    def hgetall(self, name):
        """Get all hash fields."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        if name in self.data and isinstance(self.data[name], dict):
            return self.data[name].copy()
        
        return {}
    
    def hdel(self, name, *keys):
        """Delete hash fields."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        count = 0
        
        if name in self.data and isinstance(self.data[name], dict):
            for key in keys:
                if key in self.data[name]:
                    del self.data[name][key]
                    count += 1
        
        return count
    
    def zadd(self, name, mapping):
        """Add to sorted set."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        if name not in self.data:
            self.data[name] = []
        
        count = 0
        for member, score in mapping.items():
            # Remove existing member
            self.data[name] = [(m, s) for m, s in self.data[name] if m != member]
            self.data[name].append((member, score))
            count += 1
        
        # Sort by score
        self.data[name].sort(key=lambda x: x[1])
        
        return count
    
    def zcard(self, name):
        """Get sorted set cardinality."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        return len(self.data.get(name, []))
    
    def zremrangebyscore(self, name, min_score, max_score):
        """Remove sorted set members by score range."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        if name not in self.data:
            return 0
        
        original_len = len(self.data[name])
        self.data[name] = [
            (member, score) for member, score in self.data[name]
            if not (min_score <= score <= max_score)
        ]
        
        return original_len - len(self.data[name])
    
    def zrem(self, name, *members):
        """Remove sorted set members."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        count = 0
        
        if name in self.data:
            original_len = len(self.data[name])
            self.data[name] = [
                (m, s) for m, s in self.data[name]
                if m not in members
            ]
            count = original_len - len(self.data[name])
        
        return count
    
    def keys(self, pattern="*"):
        """Get keys matching pattern."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        if pattern == "*":
            return list(self.data.keys())
        
        # Simple pattern matching (just for testing)
        import fnmatch
        return [key for key in self.data.keys() if fnmatch.fnmatch(key, pattern)]
    
    def info(self, section=None):
        """Get Redis info."""
        if not self.connection_healthy:
            raise redis.ConnectionError("Connection failed")
        
        time.sleep(self.operation_latency)
        
        return {
            "redis_version": "6.0.0",
            "used_memory": 1024 * 1024,  # 1MB
            "used_memory_human": "1M",
            "connected_clients": 1,
            "total_connections_received": 100
        }
    
    def pipeline(self):
        """Create Redis pipeline."""
        return MockRedisPipeline(self)
    
    def flushall(self):
        """Clear all data."""
        self.data.clear()
        self.expirations.clear()
        return True
    
    def simulate_connection_failure(self):
        """Simulate connection failure."""
        self.connection_healthy = False
    
    def restore_connection(self):
        """Restore connection."""
        self.connection_healthy = True
    
    def set_operation_latency(self, latency_seconds):
        """Set operation latency for performance testing."""
        self.operation_latency = latency_seconds


class MockRedisPipeline:
    """Mock Redis pipeline for batch operations."""
    
    def __init__(self, redis_client):
        self.redis_client = redis_client
        self.commands = []
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        pass
    
    def get(self, key):
        self.commands.append(('get', key))
        return self
    
    def set(self, key, value, ex=None):
        self.commands.append(('set', key, value, ex))
        return self
    
    def hset(self, name, key=None, value=None, mapping=None):
        self.commands.append(('hset', name, key, value, mapping))
        return self
    
    def expire(self, key, seconds):
        self.commands.append(('expire', key, seconds))
        return self
    
    def zadd(self, name, mapping):
        self.commands.append(('zadd', name, mapping))
        return self
    
    def zremrangebyscore(self, name, min_score, max_score):
        self.commands.append(('zremrangebyscore', name, min_score, max_score))
        return self
    
    def zcard(self, name):
        self.commands.append(('zcard', name))
        return self
    
    def zrem(self, name, *members):
        self.commands.append(('zrem', name, members))
        return self
    
    def execute(self):
        """Execute all pipeline commands."""
        results = []
        
        for command in self.commands:
            cmd = command[0]
            
            try:
                if cmd == 'get':
                    result = self.redis_client.get(command[1])
                elif cmd == 'set':
                    result = self.redis_client.set(command[1], command[2], ex=command[3])
                elif cmd == 'hset':
                    result = self.redis_client.hset(command[1], command[2], command[3], command[4])
                elif cmd == 'expire':
                    result = self.redis_client.expire(command[1], command[2])
                elif cmd == 'zadd':
                    result = self.redis_client.zadd(command[1], command[2])
                elif cmd == 'zremrangebyscore':
                    result = self.redis_client.zremrangebyscore(command[1], command[2], command[3])
                elif cmd == 'zcard':
                    result = self.redis_client.zcard(command[1])
                elif cmd == 'zrem':
                    result = self.redis_client.zrem(command[1], *command[2])
                else:
                    result = None
                
                results.append(result)
                
            except Exception as e:
                results.append(e)
        
        self.commands.clear()
        return results


class MockSupabaseClient:
    """Comprehensive Supabase client mock."""
    
    def __init__(self):
        self.data = {
            "users": [],
            "documents": [],
            "queries": [],
            "embeddings": []
        }
        self.auth_user = None
        self.connection_healthy = True
    
    @property
    def auth(self):
        return MockSupabaseAuth(self)
    
    def table(self, table_name):
        return MockSupabaseTable(self, table_name)
    
    def simulate_connection_failure(self):
        """Simulate connection failure."""
        self.connection_healthy = False
    
    def restore_connection(self):
        """Restore connection."""
        self.connection_healthy = True


class MockSupabaseAuth:
    """Mock Supabase auth client."""
    
    def __init__(self, supabase_client):
        self.supabase_client = supabase_client
    
    def sign_in_with_password(self, email, password):
        """Mock sign in."""
        if not self.supabase_client.connection_healthy:
            raise Exception("Connection failed")
        
        # Simulate authentication logic
        if email == "test@example.com" and password == "testpassword123":
            user = MockSupabaseUser("test-user-id", email)
            self.supabase_client.auth_user = user
            return MockSupabaseAuthResponse(user=user)
        else:
            raise Exception("Invalid login credentials")
    
    def sign_out(self):
        """Mock sign out."""
        self.supabase_client.auth_user = None
        return MockSupabaseAuthResponse()
    
    def get_user(self):
        """Get current user."""
        return MockSupabaseAuthResponse(user=self.supabase_client.auth_user)


class MockSupabaseTable:
    """Mock Supabase table operations."""
    
    def __init__(self, supabase_client, table_name):
        self.supabase_client = supabase_client
        self.table_name = table_name
        self.query_builder = MockSupabaseQueryBuilder(supabase_client, table_name)
    
    def select(self, columns="*"):
        """Mock select operation."""
        self.query_builder.operation = "select"
        self.query_builder.columns = columns
        return self.query_builder
    
    def insert(self, data):
        """Mock insert operation."""
        self.query_builder.operation = "insert"
        self.query_builder.data = data
        return self.query_builder
    
    def update(self, data):
        """Mock update operation."""
        self.query_builder.operation = "update"
        self.query_builder.data = data
        return self.query_builder
    
    def delete(self):
        """Mock delete operation."""
        self.query_builder.operation = "delete"
        return self.query_builder


class MockSupabaseQueryBuilder:
    """Mock Supabase query builder."""
    
    def __init__(self, supabase_client, table_name):
        self.supabase_client = supabase_client
        self.table_name = table_name
        self.operation = None
        self.columns = "*"
        self.data = None
        self.filters = []
        self.order_by = None
        self.limit_value = None
    
    def eq(self, column, value):
        """Add equality filter."""
        self.filters.append(("eq", column, value))
        return self
    
    def neq(self, column, value):
        """Add not equal filter."""
        self.filters.append(("neq", column, value))
        return self
    
    def gt(self, column, value):
        """Add greater than filter."""
        self.filters.append(("gt", column, value))
        return self
    
    def gte(self, column, value):
        """Add greater than or equal filter."""
        self.filters.append(("gte", column, value))
        return self
    
    def lt(self, column, value):
        """Add less than filter."""
        self.filters.append(("lt", column, value))
        return self
    
    def lte(self, column, value):
        """Add less than or equal filter."""
        self.filters.append(("lte", column, value))
        return self
    
    def order(self, column, ascending=True):
        """Add order by."""
        self.order_by = (column, ascending)
        return self
    
    def limit(self, count):
        """Add limit."""
        self.limit_value = count
        return self
    
    def execute(self):
        """Execute the query."""
        if not self.supabase_client.connection_healthy:
            raise Exception("Connection failed")
        
        table_data = self.supabase_client.data.get(self.table_name, [])
        
        if self.operation == "select":
            result = self._apply_filters(table_data)
            if self.order_by:
                result = self._apply_order(result)
            if self.limit_value:
                result = result[:self.limit_value]
            return MockSupabaseResponse(data=result)
        
        elif self.operation == "insert":
            if isinstance(self.data, list):
                new_items = []
                for item in self.data:
                    new_item = {**item, "id": len(table_data) + len(new_items) + 1}
                    new_items.append(new_item)
                table_data.extend(new_items)
                return MockSupabaseResponse(data=new_items)
            else:
                new_item = {**self.data, "id": len(table_data) + 1}
                table_data.append(new_item)
                return MockSupabaseResponse(data=[new_item])
        
        elif self.operation == "update":
            result = self._apply_filters(table_data)
            for item in result:
                item.update(self.data)
            return MockSupabaseResponse(data=result)
        
        elif self.operation == "delete":
            result = self._apply_filters(table_data)
            for item in result:
                if item in table_data:
                    table_data.remove(item)
            return MockSupabaseResponse(data=result)
        
        return MockSupabaseResponse(data=[])
    
    def _apply_filters(self, data):
        """Apply filters to data."""
        result = data.copy()
        
        for filter_type, column, value in self.filters:
            if filter_type == "eq":
                result = [item for item in result if item.get(column) == value]
            elif filter_type == "neq":
                result = [item for item in result if item.get(column) != value]
            elif filter_type == "gt":
                result = [item for item in result if item.get(column, 0) > value]
            elif filter_type == "gte":
                result = [item for item in result if item.get(column, 0) >= value]
            elif filter_type == "lt":
                result = [item for item in result if item.get(column, 0) < value]
            elif filter_type == "lte":
                result = [item for item in result if item.get(column, 0) <= value]
        
        return result
    
    def _apply_order(self, data):
        """Apply ordering to data."""
        column, ascending = self.order_by
        return sorted(data, key=lambda x: x.get(column, 0), reverse=not ascending)


class MockSupabaseUser:
    """Mock Supabase user."""
    
    def __init__(self, id, email, metadata=None):
        self.id = id
        self.email = email
        self.user_metadata = metadata or {}


class MockSupabaseAuthResponse:
    """Mock Supabase auth response."""
    
    def __init__(self, user=None, session=None):
        self.user = user
        self.session = session


class MockSupabaseResponse:
    """Mock Supabase response."""
    
    def __init__(self, data=None, error=None):
        self.data = data or []
        self.error = error


class MockOpenAIClient:
    """Comprehensive OpenAI client mock."""
    
    def __init__(self):
        self.chat = MockOpenAIChatCompletions()
        self.embeddings = MockOpenAIEmbeddings()
        self.api_calls = []
        self.connection_healthy = True
        self.rate_limit_enabled = False
        self.rate_limit_calls = 0
        self.rate_limit_max = 10
    
    def simulate_connection_failure(self):
        """Simulate connection failure."""
        self.connection_healthy = False
    
    def restore_connection(self):
        """Restore connection."""
        self.connection_healthy = True
    
    def enable_rate_limiting(self, max_calls=10):
        """Enable rate limiting simulation."""
        self.rate_limit_enabled = True
        self.rate_limit_max = max_calls
        self.rate_limit_calls = 0
    
    def disable_rate_limiting(self):
        """Disable rate limiting."""
        self.rate_limit_enabled = False


class MockOpenAIChatCompletions:
    """Mock OpenAI chat completions."""
    
    def __init__(self):
        self.parent = None
    
    def create(self, model, messages, **kwargs):
        """Mock chat completion."""
        if not self.parent.connection_healthy:
            raise Exception("OpenAI API connection failed")
        
        if self.parent.rate_limit_enabled:
            self.parent.rate_limit_calls += 1
            if self.parent.rate_limit_calls > self.parent.rate_limit_max:
                raise Exception("Rate limit exceeded (429)")
        
        # Log API call
        self.parent.api_calls.append({
            "type": "chat_completion",
            "model": model,
            "messages": messages,
            "timestamp": time.time()
        })
        
        # Generate mock response based on input
        response_content = self._generate_response_content(messages)
        
        return MockOpenAIChatResponse(
            content=response_content,
            model=model,
            usage={
                "prompt_tokens": sum(len(msg.get("content", "").split()) for msg in messages),
                "completion_tokens": len(response_content.split()),
                "total_tokens": sum(len(msg.get("content", "").split()) for msg in messages) + len(response_content.split())
            }
        )
    
    def _generate_response_content(self, messages):
        """Generate realistic response content."""
        last_message = messages[-1] if messages else {}
        user_content = last_message.get("content", "").lower()
        
        if "hello" in user_content or "hi" in user_content:
            return "Hello! How can I help you today?"
        elif "document" in user_content:
            return "I can help you analyze and understand the content of your documents."
        elif "what is" in user_content:
            return f"Based on the information provided, I can explain that topic for you."
        elif "error" in user_content:
            return "I understand you're experiencing an issue. Let me help you resolve it."
        else:
            return "I'm here to help you with your questions about the uploaded documents."


class MockOpenAIChatResponse:
    """Mock OpenAI chat response."""
    
    def __init__(self, content, model, usage):
        self.choices = [MockOpenAIChoice(content)]
        self.model = model
        self.usage = MockOpenAIUsage(**usage)


class MockOpenAIChoice:
    """Mock OpenAI choice."""
    
    def __init__(self, content):
        self.message = MockOpenAIMessage(content)
        self.finish_reason = "stop"


class MockOpenAIMessage:
    """Mock OpenAI message."""
    
    def __init__(self, content):
        self.content = content
        self.role = "assistant"


class MockOpenAIUsage:
    """Mock OpenAI usage statistics."""
    
    def __init__(self, prompt_tokens, completion_tokens, total_tokens):
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.total_tokens = total_tokens


class MockOpenAIEmbeddings:
    """Mock OpenAI embeddings."""
    
    def __init__(self):
        self.parent = None
    
    def create(self, input, model="text-embedding-3-small", **kwargs):
        """Mock embedding creation."""
        if not self.parent.connection_healthy:
            raise Exception("OpenAI API connection failed")
        
        if self.parent.rate_limit_enabled:
            self.parent.rate_limit_calls += 1
            if self.parent.rate_limit_calls > self.parent.rate_limit_max:
                raise Exception("Rate limit exceeded (429)")
        
        # Log API call
        self.parent.api_calls.append({
            "type": "embeddings",
            "input": input,
            "model": model,
            "timestamp": time.time()
        })
        
        # Generate mock embeddings
        if isinstance(input, str):
            input_list = [input]
        else:
            input_list = input
        
        embeddings = []
        for text in input_list:
            # Generate deterministic but realistic embedding
            import hashlib
            hash_obj = hashlib.md5(text.encode())
            seed = int(hash_obj.hexdigest()[:8], 16)
            
            # Generate 1536-dimensional embedding (OpenAI text-embedding-3-small size)
            import random
            random.seed(seed)
            embedding = [random.uniform(-1, 1) for _ in range(1536)]
            
            embeddings.append(MockOpenAIEmbedding(embedding))
        
        return MockOpenAIEmbeddingResponse(embeddings, model)


class MockOpenAIEmbedding:
    """Mock OpenAI embedding."""
    
    def __init__(self, embedding):
        self.embedding = embedding
        self.index = 0
        self.object = "embedding"


class MockOpenAIEmbeddingResponse:
    """Mock OpenAI embedding response."""
    
    def __init__(self, embeddings, model):
        self.data = embeddings
        self.model = model
        self.object = "list"
        self.usage = MockOpenAIUsage(
            prompt_tokens=sum(len(str(emb.embedding)) for emb in embeddings),
            completion_tokens=0,
            total_tokens=sum(len(str(emb.embedding)) for emb in embeddings)
        )


class TestDataFactory:
    """Factory for creating test data objects."""
    
    @staticmethod
    def create_user_data(
        username: str = "testuser",
        email: str = "test@example.com",
        is_active: bool = True,
        **kwargs
    ) -> Dict[str, Any]:
        """Create test user data."""
        return {
            "id": kwargs.get("id", 1),
            "username": username,
            "email": email,
            "is_active": is_active,
            "created_at": kwargs.get("created_at", datetime.utcnow().isoformat()),
            "updated_at": kwargs.get("updated_at", datetime.utcnow().isoformat()),
            **kwargs
        }
    
    @staticmethod
    def create_document_data(
        filename: str = "test_document.txt",
        content: str = "Test document content for analysis.",
        **kwargs
    ) -> Dict[str, Any]:
        """Create test document data."""
        return {
            "id": kwargs.get("id", 1),
            "filename": filename,
            "content": content,
            "content_type": kwargs.get("content_type", "text/plain"),
            "size": kwargs.get("size", len(content)),
            "upload_date": kwargs.get("upload_date", datetime.utcnow().isoformat()),
            "user_id": kwargs.get("user_id", 1),
            **kwargs
        }
    
    @staticmethod
    def create_query_data(
        query: str = "What is this document about?",
        **kwargs
    ) -> Dict[str, Any]:
        """Create test query data."""
        return {
            "id": kwargs.get("id", 1),
            "query": query,
            "response": kwargs.get("response", "This document is about testing."),
            "timestamp": kwargs.get("timestamp", datetime.utcnow().isoformat()),
            "user_id": kwargs.get("user_id", 1),
            "document_id": kwargs.get("document_id", 1),
            **kwargs
        }
    
    @staticmethod
    def create_jwt_token_data(
        user_id: str = "test-user-id",
        username: str = "testuser",
        expires_minutes: int = 30,
        **kwargs
    ) -> Dict[str, Any]:
        """Create test JWT token data."""
        return {
            "sub": user_id,
            "username": username,
            "email": kwargs.get("email", "test@example.com"),
            "type": kwargs.get("type", "access"),
            "jti": kwargs.get("jti", f"test-jti-{int(time.time())}"),
            "exp": int((datetime.utcnow() + timedelta(minutes=expires_minutes)).timestamp()),
            "iat": int(datetime.utcnow().timestamp()),
            **kwargs
        }
    
    @staticmethod
    def create_file_upload_data(
        filename: str = "test.txt",
        content: bytes = b"Test file content",
        **kwargs
    ) -> Dict[str, Any]:
        """Create test file upload data."""
        return {
            "filename": filename,
            "content": content,
            "content_type": kwargs.get("content_type", "text/plain"),
            "size": len(content),
            **kwargs
        }
    
    @staticmethod
    def create_temp_file(
        content: str = "Test file content",
        filename: str = "test.txt",
        directory: Optional[Path] = None
    ) -> Path:
        """Create a temporary file for testing."""
        if directory is None:
            directory = Path(tempfile.gettempdir()) / "rag_agent_tests"
        
        directory.mkdir(exist_ok=True)
        file_path = directory / filename
        file_path.write_text(content, encoding='utf-8')
        
        return file_path
    
    @staticmethod
    def create_large_document_content(size_kb: int = 100) -> str:
        """Create large document content for performance testing."""
        base_text = """
        This is a comprehensive test document that contains multiple paragraphs
        and sections to simulate a real-world document processing scenario.
        The content is designed to test various aspects of the RAG system
        including tokenization, chunking, embedding generation, and retrieval.
        """
        
        # Calculate repetitions needed to reach desired size
        target_bytes = size_kb * 1024
        repetitions = target_bytes // len(base_text.encode('utf-8'))
        
        return (base_text * repetitions)[:target_bytes]


# Global fixture instances
@pytest.fixture
def mock_redis_client():
    """Provide a mock Redis client."""
    return MockRedisClient()


@pytest.fixture
def mock_supabase_client():
    """Provide a mock Supabase client."""
    return MockSupabaseClient()


@pytest.fixture
def mock_openai_client():
    """Provide a mock OpenAI client."""
    client = MockOpenAIClient()
    client.chat.parent = client
    client.embeddings.parent = client
    return client


@pytest.fixture
def test_data_factory():
    """Provide test data factory."""
    return TestDataFactory()


@pytest.fixture
def temp_test_directory():
    """Provide temporary directory for test files."""
    temp_dir = Path(tempfile.mkdtemp(prefix="rag_agent_test_"))
    yield temp_dir
    
    # Cleanup
    import shutil
    if temp_dir.exists():
        shutil.rmtree(temp_dir)


@pytest.fixture
def mock_http_client():
    """Provide mock HTTP client for external API testing."""
    with patch('httpx.AsyncClient') as mock_client:
        mock_instance = Mock()
        
        # Configure default responses
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "success"}
        mock_response.text = "Mock response text"
        
        mock_instance.get = AsyncMock(return_value=mock_response)
        mock_instance.post = AsyncMock(return_value=mock_response)
        mock_instance.put = AsyncMock(return_value=mock_response)
        mock_instance.delete = AsyncMock(return_value=mock_response)
        
        mock_client.return_value.__aenter__.return_value = mock_instance
        mock_client.return_value.__aexit__ = AsyncMock(return_value=None)
        
        yield mock_instance


@pytest.fixture(autouse=True)
def mock_external_dependencies():
    """Automatically mock external dependencies for all tests."""
    with patch('redis.Redis') as mock_redis, \
         patch('redis.from_url') as mock_redis_from_url, \
         patch('openai.OpenAI') as mock_openai:
        
        # Configure Redis mocks
        redis_instance = MockRedisClient()
        mock_redis.return_value = redis_instance
        mock_redis_from_url.return_value = redis_instance
        
        # Configure OpenAI mock
        openai_instance = MockOpenAIClient()
        openai_instance.chat.parent = openai_instance
        openai_instance.embeddings.parent = openai_instance
        mock_openai.return_value = openai_instance
        
        yield {
            'redis': redis_instance,
            'openai': openai_instance
        }


@pytest.fixture
def performance_test_config():
    """Configuration for performance tests."""
    return {
        'max_response_time': 1.0,  # seconds
        'max_memory_usage': 100 * 1024 * 1024,  # 100MB
        'concurrent_users': 10,
        'requests_per_user': 50,
        'rate_limit_threshold': 100  # requests per minute
    }


@pytest.fixture
def security_test_config():
    """Configuration for security tests."""
    return {
        'sensitive_data_patterns': [
            'password', 'secret', 'key', 'token', 'sk-',
            'eyJ', 'bearer', 'postgresql://', 'redis://'
        ],
        'xss_payloads': [
            '<script>alert("xss")</script>',
            'javascript:alert("xss")',
            '<img src=x onerror=alert("xss")>'
        ],
        'sql_injection_payloads': [
            "'; DROP TABLE users; --",
            "1' OR '1'='1",
            "admin'--"
        ]
    }


if __name__ == "__main__":
    # Test the fixtures
    print("Testing mock Redis client...")
    redis_client = MockRedisClient()
    redis_client.set("test_key", "test_value", ex=60)
    print(f"Redis get: {redis_client.get('test_key')}")
    
    print("\nTesting mock OpenAI client...")
    openai_client = MockOpenAIClient()
    openai_client.chat.parent = openai_client
    response = openai_client.chat.create(
        model="gpt-3.5-turbo",
        messages=[{"role": "user", "content": "Hello"}]
    )
    print(f"OpenAI response: {response.choices[0].message.content}")
    
    print("\nAll fixtures working correctly!")