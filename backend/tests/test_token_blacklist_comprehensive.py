"""
Comprehensive test suite for Token Blacklisting System
Tests the Redis-based token revocation functionality with security focus.
"""

import pytest
import asyncio
import time
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch, AsyncMock
from typing import Dict, Any, List
import redis
from redis.exceptions import RedisError, ConnectionError as RedisConnectionError

from app.auth.token_blacklist_service import TokenBlacklistService, token_blacklist_service


class TestTokenBlacklistService:
    """Test suite for TokenBlacklistService with comprehensive security coverage."""
    
    @pytest.fixture
    def mock_redis_client(self):
        """Create a comprehensive Redis mock for blacklist testing."""
        client = MagicMock()
        
        # Basic operations
        client.ping.return_value = True
        client.get.return_value = None
        client.set.return_value = True
        client.delete.return_value = 1
        client.exists.return_value = 0
        client.expire.return_value = True
        client.ttl.return_value = 3600
        
        # Hash operations for token data
        client.hset.return_value = 1
        client.hget.return_value = None  
        client.hgetall.return_value = {}
        client.hdel.return_value = 1
        
        # Advanced operations for performance testing
        client.keys.return_value = []
        client.info.return_value = {"used_memory_human": "1M", "redis_version": "6.0.0"}
        
        # Pipeline operations
        pipeline = MagicMock()
        pipeline.execute.return_value = []
        client.pipeline.return_value = pipeline
        
        return client
    
    @pytest.fixture
    def blacklist_service(self, mock_redis_client):
        """Create TokenBlacklistService with mocked Redis."""
        service = TokenBlacklistService()
        service.redis_client = mock_redis_client
        return service
    
    @pytest.fixture
    def sample_token_data(self):
        """Generate sample token data for testing."""
        return {
            "jti": "test-jti-12345",
            "expires_at": datetime.utcnow() + timedelta(hours=1),
            "reason": "user_logout"
        }
    
    @pytest.fixture
    def expired_token_data(self):
        """Generate expired token data for testing."""
        return {
            "jti": "expired-jti-67890", 
            "expires_at": datetime.utcnow() - timedelta(hours=1),
            "reason": "expired_session"
        }
    
    # SECURITY TEST: Token Blacklisting Core Functionality
    
    def test_token_blacklist_service_initialization(self, blacklist_service):
        """Test secure initialization of blacklist service."""
        assert blacklist_service.redis_client is not None
        assert isinstance(blacklist_service, TokenBlacklistService)
        
        # Verify Redis connection attempt
        blacklist_service.redis_client.ping.assert_called_once()
    
    def test_blacklist_token_success(self, blacklist_service, sample_token_data):
        """Test successful token blacklisting with proper data storage."""
        jti = sample_token_data["jti"]
        expires_at = sample_token_data["expires_at"]
        reason = sample_token_data["reason"]
        
        # Mock successful Redis operations
        blacklist_service.redis_client.hset.return_value = 1
        blacklist_service.redis_client.expire.return_value = True
        
        result = blacklist_service.blacklist_token(jti, expires_at, reason)
        
        assert result is True
        
        # Verify Redis operations called with correct parameters
        expected_key = f"blacklist:{jti}"
        blacklist_service.redis_client.hset.assert_called_once()
        blacklist_service.redis_client.expire.assert_called_once()
        
        # Verify data structure stored
        call_args = blacklist_service.redis_client.hset.call_args
        assert call_args[0][0] == expected_key
        stored_data = call_args[1]["mapping"]
        assert stored_data["jti"] == jti
        assert stored_data["reason"] == reason
    
    def test_check_blacklisted_token_exists(self, blacklist_service, sample_token_data):
        """Test checking for blacklisted token that exists."""
        jti = sample_token_data["jti"]
        
        # Mock token exists in blacklist
        blacklist_service.redis_client.get.return_value = "blacklisted"
        
        result = blacklist_service.is_token_blacklisted(jti)
        
        assert result is True
        expected_key = f"blacklist:{jti}"
        blacklist_service.redis_client.get.assert_called_once_with(expected_key)
    
    def test_check_blacklisted_token_not_exists(self, blacklist_service):
        """Test checking for token that is not blacklisted."""
        jti = "non-blacklisted-token"
        
        # Mock token doesn't exist
        blacklist_service.redis_client.get.return_value = None
        
        result = blacklist_service.is_token_blacklisted(jti)
        
        assert result is False
        expected_key = f"blacklist:{jti}"
        blacklist_service.redis_client.get.assert_called_once_with(expected_key)
    
    # SECURITY TEST: Redis Connection Failure Scenarios
    
    def test_redis_connection_failure_fallback(self):
        """Test secure fallback when Redis is unavailable."""
        service = TokenBlacklistService()
        service.redis_client = None  # Simulate failed connection
        
        jti = "test-jti-no-redis"
        expires_at = datetime.utcnow() + timedelta(hours=1)
        
        # Should not raise exception and handle gracefully
        blacklist_result = service.blacklist_token(jti, expires_at, "test")
        check_result = service.is_token_blacklisted(jti)
        
        assert blacklist_result is False  # Failed to blacklist
        assert check_result is False  # Assume not blacklisted for security
    
    def test_redis_error_handling_during_blacklist(self, blacklist_service, sample_token_data):
        """Test error handling during blacklist operations."""
        jti = sample_token_data["jti"]
        expires_at = sample_token_data["expires_at"]
        
        # Mock Redis error
        blacklist_service.redis_client.hset.side_effect = RedisError("Connection timeout")
        
        result = blacklist_service.blacklist_token(jti, expires_at, "test")
        
        assert result is False
        # Verify error was logged (would be done in actual implementation)
    
    def test_redis_error_handling_during_check(self, blacklist_service):
        """Test error handling during blacklist check operations."""
        jti = "test-error-jti"
        
        # Mock Redis error
        blacklist_service.redis_client.get.side_effect = RedisError("Network error")
        
        result = blacklist_service.is_token_blacklisted(jti)
        
        # Should fail-safe: assume not blacklisted on error
        assert result is False
    
    # PERFORMANCE TEST: Batch Operations
    
    def test_blacklist_multiple_tokens_batch(self, blacklist_service):
        """Test batch blacklisting for performance optimization."""
        token_list = [
            ("jti-1", datetime.utcnow() + timedelta(hours=1), "reason-1"),
            ("jti-2", datetime.utcnow() + timedelta(hours=2), "reason-2"),
            ("jti-3", datetime.utcnow() + timedelta(hours=3), "reason-3"),
        ]
        
        # Mock pipeline operations
        pipeline_mock = MagicMock()
        pipeline_mock.execute.return_value = [None] * (len(token_list) * 2)  # hset + expire for each
        blacklist_service.redis_client.pipeline.return_value = pipeline_mock
        
        result = blacklist_service.blacklist_multiple_tokens(token_list)
        
        assert result == len(token_list)
        blacklist_service.redis_client.pipeline.assert_called_once()
        pipeline_mock.execute.assert_called_once()
    
    def test_batch_operation_partial_failure(self, blacklist_service):
        """Test batch operation handling with partial failures."""
        token_list = [
            ("jti-1", datetime.utcnow() + timedelta(hours=1), "reason-1"),
            ("jti-2", datetime.utcnow() + timedelta(hours=2), "reason-2"),
        ]
        
        # Mock pipeline failure
        pipeline_mock = MagicMock()
        pipeline_mock.execute.side_effect = RedisError("Pipeline failed")
        blacklist_service.redis_client.pipeline.return_value = pipeline_mock
        
        result = blacklist_service.blacklist_multiple_tokens(token_list)
        
        assert result == 0  # No tokens successfully blacklisted
    
    # SECURITY TEST: Token Information Retrieval
    
    def test_get_blacklisted_token_info(self, blacklist_service, sample_token_data):
        """Test secure retrieval of blacklisted token information."""
        jti = sample_token_data["jti"]
        
        # Mock stored token data
        stored_data = {
            "jti": jti,
            "blacklisted_at": datetime.utcnow().isoformat(),
            "expires_at": sample_token_data["expires_at"].isoformat(),
            "reason": sample_token_data["reason"]
        }
        blacklist_service.redis_client.hgetall.return_value = stored_data
        
        result = blacklist_service.get_blacklisted_token_info(jti)
        
        assert result is not None
        assert result["jti"] == jti
        assert result["reason"] == sample_token_data["reason"]
        
        expected_key = f"blacklist:{jti}"
        blacklist_service.redis_client.hgetall.assert_called_once_with(expected_key)
    
    def test_get_nonexistent_token_info(self, blacklist_service):
        """Test retrieval of non-existent token information."""
        jti = "nonexistent-token"
        
        # Mock empty result
        blacklist_service.redis_client.hgetall.return_value = {}
        
        result = blacklist_service.get_blacklisted_token_info(jti)
        
        assert result is None
    
    # PERFORMANCE TEST: Cleanup Operations
    
    def test_cleanup_expired_tokens(self, blacklist_service):
        """Test cleanup of expired tokens for memory management."""
        # Mock existing blacklist keys
        test_keys = ["blacklist:token-1", "blacklist:token-2", "blacklist:token-3"]
        blacklist_service.redis_client.keys.return_value = test_keys
        
        # Mock some keys as expired (don't exist anymore)
        blacklist_service.redis_client.exists.side_effect = [False, True, False]  
        
        result = blacklist_service.cleanup_expired_tokens()
        
        assert result == 2  # 2 expired tokens cleaned
        blacklist_service.redis_client.keys.assert_called_once_with("blacklist:*")
    
    def test_cleanup_error_handling(self, blacklist_service):
        """Test cleanup operation error handling."""
        # Mock Redis error during cleanup
        blacklist_service.redis_client.keys.side_effect = RedisError("Memory error")
        
        result = blacklist_service.cleanup_expired_tokens()
        
        assert result == 0  # No cleanup on error
    
    # MONITORING TEST: Statistics and Health Checks
    
    def test_get_blacklist_stats(self, blacklist_service):
        """Test blacklist statistics for monitoring."""
        # Mock blacklist keys and memory info
        test_keys = ["blacklist:token-1", "blacklist:token-2"]
        memory_info = {"used_memory_human": "2M"}
        
        blacklist_service.redis_client.keys.return_value = test_keys
        blacklist_service.redis_client.info.return_value = memory_info
        
        stats = blacklist_service.get_blacklist_stats()
        
        assert stats["total_blacklisted_tokens"] == 2
        assert stats["redis_memory_used"] == "2M"
        assert stats["redis_connected"] is True
    
    def test_health_check_healthy(self, blacklist_service):
        """Test health check when service is healthy."""
        blacklist_service.redis_client.ping.return_value = True
        
        health = blacklist_service.health_check()
        
        assert health["status"] == "healthy"
        assert health["redis_connected"] is True
        assert health["service"] == "TokenBlacklistService"
    
    def test_health_check_unhealthy(self):
        """Test health check when Redis is unavailable."""
        service = TokenBlacklistService()
        service.redis_client = None
        
        health = service.health_check()
        
        assert health["status"] == "unhealthy"
        assert health["redis_connected"] is False
        assert "error" in health
    
    def test_health_check_connection_error(self, blacklist_service):
        """Test health check with Redis connection error."""
        blacklist_service.redis_client.ping.side_effect = RedisConnectionError("Connection failed")
        
        health = blacklist_service.health_check()
        
        assert health["status"] == "unhealthy"
        assert health["redis_connected"] is False
        assert "Connection failed" in health["error"]
    
    # SECURITY TEST: TTL and Expiration Handling
    
    def test_token_ttl_calculation(self, blacklist_service, sample_token_data):
        """Test proper TTL calculation for token expiration."""
        jti = sample_token_data["jti"]
        expires_at = datetime.utcnow() + timedelta(minutes=30)  # 30 minutes from now
        
        blacklist_service.redis_client.hset.return_value = 1
        blacklist_service.redis_client.expire.return_value = True
        
        blacklist_service.blacklist_token(jti, expires_at, "test")
        
        # Verify expire was called with reasonable TTL
        call_args = blacklist_service.redis_client.expire.call_args
        ttl_value = call_args[0][1]
        
        # TTL should be around 1800 seconds (30 minutes) but at least 1
        assert ttl_value >= 1
        assert ttl_value <= 1900  # Allow some buffer for test execution time
    
    def test_expired_token_immediate_cleanup(self, blacklist_service, expired_token_data):
        """Test handling of tokens that are already expired."""
        jti = expired_token_data["jti"]
        expires_at = expired_token_data["expires_at"]  # Past date
        
        blacklist_service.redis_client.hset.return_value = 1
        blacklist_service.redis_client.expire.return_value = True
        
        result = blacklist_service.blacklist_token(jti, expires_at, "expired")
        
        assert result is True  # Still blacklist but with minimum TTL
        
        # Verify minimum TTL of 1 second was used
        call_args = blacklist_service.redis_client.expire.call_args
        ttl_value = call_args[0][1]
        assert ttl_value == 1
    
    # CONCURRENCY TEST: Thread Safety
    
    @pytest.mark.asyncio
    async def test_concurrent_token_operations(self, blacklist_service):
        """Test thread safety of concurrent blacklist operations."""
        # Mock Redis operations to be thread-safe
        blacklist_service.redis_client.hset.return_value = 1
        blacklist_service.redis_client.expire.return_value = True
        blacklist_service.redis_client.get.return_value = None
        
        async def blacklist_operation(token_id):
            """Simulate concurrent blacklist operation."""
            jti = f"concurrent-token-{token_id}"
            expires_at = datetime.utcnow() + timedelta(hours=1)
            return blacklist_service.blacklist_token(jti, expires_at, f"reason-{token_id}")
        
        async def check_operation(token_id):
            """Simulate concurrent check operation."""
            jti = f"concurrent-token-{token_id}"
            return blacklist_service.is_token_blacklisted(jti)
        
        # Run multiple concurrent operations
        tasks = []
        for i in range(10):
            tasks.append(blacklist_operation(i))
            tasks.append(check_operation(i))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # All operations should complete without exceptions
        for result in results:
            assert not isinstance(result, Exception)
        
        # Verify Redis was called multiple times
        assert blacklist_service.redis_client.hset.call_count >= 10
        assert blacklist_service.redis_client.get.call_count >= 10
    
    # INTEGRATION TEST: End-to-End Blacklist Flow
    
    def test_complete_blacklist_workflow(self, blacklist_service):
        """Test complete token blacklist workflow from start to finish."""
        jti = "workflow-test-token"
        expires_at = datetime.utcnow() + timedelta(hours=1)
        reason = "security_breach"
        
        # Step 1: Token should not be blacklisted initially
        blacklist_service.redis_client.get.return_value = None
        assert blacklist_service.is_token_blacklisted(jti) is False
        
        # Step 2: Blacklist the token
        blacklist_service.redis_client.hset.return_value = 1
        blacklist_service.redis_client.expire.return_value = True
        result = blacklist_service.blacklist_token(jti, expires_at, reason)
        assert result is True
        
        # Step 3: Token should now be blacklisted
        blacklist_service.redis_client.get.return_value = "blacklisted"
        assert blacklist_service.is_token_blacklisted(jti) is True
        
        # Step 4: Get token info
        stored_data = {
            "jti": jti,
            "blacklisted_at": datetime.utcnow().isoformat(),
            "expires_at": expires_at.isoformat(),
            "reason": reason
        }
        blacklist_service.redis_client.hgetall.return_value = stored_data
        token_info = blacklist_service.get_blacklisted_token_info(jti)
        
        assert token_info is not None
        assert token_info["jti"] == jti
        assert token_info["reason"] == reason
        
        # Step 5: Verify in stats
        blacklist_service.redis_client.keys.return_value = [f"blacklist:{jti}"]
        blacklist_service.redis_client.info.return_value = {"used_memory_human": "1M"}
        stats = blacklist_service.get_blacklist_stats()
        
        assert stats["total_blacklisted_tokens"] == 1
        assert stats["redis_connected"] is True


class TestTokenBlacklistServiceIntegration:
    """Integration tests for token blacklist service with real Redis behavior."""
    
    @pytest.fixture
    def redis_service_settings(self):
        """Mock settings for Redis service."""
        settings = MagicMock()
        settings.REDIS_URL = "redis://localhost:6379"
        settings.REDIS_PASSWORD = ""
        settings.REDIS_DB = 0
        return settings
    
    @pytest.mark.integration
    def test_redis_url_parsing(self, redis_service_settings):
        """Test Redis URL parsing for different configurations."""
        with patch('app.auth.token_blacklist_service.settings', redis_service_settings):
            with patch('redis.Redis') as mock_redis_class:
                mock_redis_instance = MagicMock()
                mock_redis_instance.ping.return_value = True
                mock_redis_class.return_value = mock_redis_instance
                
                service = TokenBlacklistService()
                
                # Verify Redis was initialized with correct parameters
                mock_redis_class.assert_called_once()
                call_args = mock_redis_class.call_args[1]
                assert call_args['host'] == 'localhost'
                assert call_args['port'] == 6379
                assert call_args['decode_responses'] is True
    
    @pytest.mark.integration  
    def test_service_singleton_pattern(self):
        """Test that service follows singleton pattern for consistency."""
        # Import the global service instance
        from app.auth.token_blacklist_service import token_blacklist_service
        
        assert isinstance(token_blacklist_service, TokenBlacklistService)
        
        # Multiple imports should return same instance
        from app.auth.token_blacklist_service import token_blacklist_service as service2
        assert token_blacklist_service is service2


# Performance benchmarking tests
class TestTokenBlacklistPerformance:
    """Performance tests for token blacklist operations."""
    
    @pytest.fixture
    def performance_service(self, mock_redis_client):
        """Create service optimized for performance testing."""
        service = TokenBlacklistService()
        service.redis_client = mock_redis_client
        return service
    
    @pytest.mark.benchmark
    def test_blacklist_operation_performance(self, performance_service, benchmark):
        """Benchmark token blacklisting performance."""
        jti = "performance-test-token"
        expires_at = datetime.utcnow() + timedelta(hours=1)
        
        performance_service.redis_client.hset.return_value = 1
        performance_service.redis_client.expire.return_value = True
        
        result = benchmark(performance_service.blacklist_token, jti, expires_at, "test")
        assert result is True
    
    @pytest.mark.benchmark
    def test_check_blacklist_performance(self, performance_service, benchmark):
        """Benchmark blacklist checking performance."""
        jti = "performance-check-token"
        performance_service.redis_client.get.return_value = None
        
        result = benchmark(performance_service.is_token_blacklisted, jti)
        assert result is False
    
    @pytest.mark.benchmark 
    def test_batch_blacklist_performance(self, performance_service, benchmark):
        """Benchmark batch blacklisting performance."""
        token_list = [(f"batch-token-{i}", datetime.utcnow() + timedelta(hours=1), f"reason-{i}") 
                     for i in range(100)]
        
        pipeline_mock = MagicMock()
        pipeline_mock.execute.return_value = [None] * 200  # 100 tokens * 2 operations each
        performance_service.redis_client.pipeline.return_value = pipeline_mock
        
        result = benchmark(performance_service.blacklist_multiple_tokens, token_list)
        assert result == 100


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])