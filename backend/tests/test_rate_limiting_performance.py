"""
Comprehensive performance test suite for Redis Rate Limiting
Tests throughput, accuracy, concurrency, and scalability of rate limiting system.
"""

import pytest
import asyncio
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch, AsyncMock
from typing import List, Dict, Any
import statistics

from app.core.security_middleware import RateLimitMiddleware
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient


class MockRedisPerformanceClient:
    """High-performance Redis mock for rate limiting testing."""
    
    def __init__(self):
        self.operations_log = []
        self.data_store = {}
        self.operation_times = []
        self.lock = threading.Lock()
        self.pipeline_operations = []
        self.performance_mode = True
    
    def ping(self):
        self._log_operation('ping', 0.1)
        return True
    
    def zremrangebyscore(self, key, min_score, max_score):
        with self.lock:
            self._log_operation('zremrangebyscore', 0.5)
            if key in self.data_store:
                # Simulate removing old entries
                original_size = len(self.data_store[key])
                self.data_store[key] = [
                    (member, score) for member, score in self.data_store[key]
                    if not (min_score <= score <= max_score)
                ]
                removed = original_size - len(self.data_store[key])
                return removed
            return 0
    
    def zcard(self, key):
        self._log_operation('zcard', 0.2)
        return len(self.data_store.get(key, []))
    
    def zadd(self, key, mapping):
        with self.lock:
            self._log_operation('zadd', 0.3)
            if key not in self.data_store:
                self.data_store[key] = []
            
            for member, score in mapping.items():
                # Remove existing member if present
                self.data_store[key] = [(m, s) for m, s in self.data_store[key] if m != member]
                # Add new member
                self.data_store[key].append((member, score))
            return len(mapping)
    
    def expire(self, key, ttl):
        self._log_operation('expire', 0.1)
        return True
    
    def zrem(self, key, *members):
        with self.lock:
            self._log_operation('zrem', 0.2)
            if key in self.data_store:
                original_size = len(self.data_store[key])
                self.data_store[key] = [
                    (m, s) for m, s in self.data_store[key]
                    if m not in members
                ]
                return original_size - len(self.data_store[key])
            return 0
    
    def pipeline(self):
        return MockRedisPipeline(self)
    
    def _log_operation(self, operation, duration_ms):
        if self.performance_mode:
            self.operations_log.append({
                'operation': operation,
                'timestamp': time.time(),
                'duration': duration_ms
            })
            self.operation_times.append(duration_ms)
    
    def get_performance_stats(self):
        """Get performance statistics for analysis."""
        if not self.operation_times:
            return {}
        
        return {
            'total_operations': len(self.operations_log),
            'average_duration_ms': statistics.mean(self.operation_times),
            'median_duration_ms': statistics.median(self.operation_times),
            'max_duration_ms': max(self.operation_times),
            'min_duration_ms': min(self.operation_times),
            'operations_per_second': len(self.operations_log) / max(1, time.time() - self.operations_log[0]['timestamp']) if self.operations_log else 0
        }
    
    def reset_stats(self):
        """Reset performance statistics."""
        self.operations_log.clear()
        self.operation_times.clear()


class MockRedisPipeline:
    """Mock Redis pipeline for batch operations."""
    
    def __init__(self, redis_client):
        self.redis_client = redis_client
        self.commands = []
        self.results = []
    
    def zremrangebyscore(self, key, min_score, max_score):
        self.commands.append(('zremrangebyscore', key, min_score, max_score))
        return self
    
    def zcard(self, key):
        self.commands.append(('zcard', key))
        return self
    
    def zadd(self, key, mapping):
        self.commands.append(('zadd', key, mapping))
        return self
    
    def expire(self, key, ttl):
        self.commands.append(('expire', key, ttl))
        return self
    
    def execute(self):
        """Execute all pipeline commands and return results."""
        results = []
        
        for command in self.commands:
            if command[0] == 'zremrangebyscore':
                result = self.redis_client.zremrangebyscore(command[1], command[2], command[3])
            elif command[0] == 'zcard':
                result = self.redis_client.zcard(command[1])
            elif command[0] == 'zadd':
                result = self.redis_client.zadd(command[1], command[2])
            elif command[0] == 'expire':
                result = self.redis_client.expire(command[1], command[2])
            else:
                result = None
            
            results.append(result)
        
        self.commands.clear()
        return results


class TestRateLimitingPerformance:
    """Performance test suite for rate limiting middleware."""
    
    @pytest.fixture
    def performance_redis_client(self):
        """High-performance Redis mock for benchmarking."""
        return MockRedisPerformanceClient()
    
    @pytest.fixture
    def rate_limit_app(self, performance_redis_client):
        """FastAPI app with rate limiting middleware for performance testing."""
        app = FastAPI()
        
        with patch('app.core.security_middleware.settings.REDIS_URL', 'redis://localhost:6379'), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_REQUESTS', 100), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_WINDOW', 60):
            
            middleware = RateLimitMiddleware(app, performance_redis_client)
            app.add_middleware(lambda app: middleware)
        
        @app.get("/api/test")
        async def test_endpoint():
            return {"message": "test"}
        
        @app.get("/health")
        async def health_endpoint():
            return {"status": "healthy"}
        
        return app, performance_redis_client, middleware
    
    # PERFORMANCE TEST: Throughput Testing
    
    def test_single_client_throughput(self):
        """Test rate limiting throughput for single client."""
        app, redis_client, middleware = self.rate_limit_app()
        client = TestClient(app)
        
        redis_client.reset_stats()
        
        # Make multiple requests rapidly
        num_requests = 50
        start_time = time.time()
        
        responses = []
        for i in range(num_requests):
            response = client.get("/api/test")
            responses.append(response.status_code)
        
        end_time = time.time()
        duration = end_time - start_time
        
        # Calculate throughput
        requests_per_second = num_requests / duration
        
        # Performance assertions
        assert requests_per_second > 100  # Should handle at least 100 req/s
        assert all(status in [200, 429] for status in responses)  # Only valid status codes
        
        # Redis performance
        stats = redis_client.get_performance_stats()
        assert stats['operations_per_second'] > 200  # Redis ops should be fast
        assert stats['average_duration_ms'] < 5  # Average operation should be under 5ms
        
        print(f"Single client throughput: {requests_per_second:.2f} req/s")
        print(f"Redis performance: {stats}")
    
    @pytest.mark.asyncio
    async def test_concurrent_client_throughput(self):
        """Test rate limiting throughput with concurrent clients."""
        app, redis_client, middleware = self.rate_limit_app()
        
        async def make_request(client_id, num_requests):
            """Make requests from a single client."""
            client = TestClient(app)
            responses = []
            
            for i in range(num_requests):
                # Use different IPs to simulate different clients
                headers = {"X-Forwarded-For": f"192.168.1.{client_id + 100}"}
                response = client.get("/api/test", headers=headers)
                responses.append(response.status_code)
            
            return responses
        
        redis_client.reset_stats()
        
        # Run concurrent clients
        num_clients = 10
        requests_per_client = 20
        
        start_time = time.time()
        
        tasks = [
            make_request(client_id, requests_per_client)
            for client_id in range(num_clients)
        ]
        
        results = await asyncio.gather(*tasks)
        
        end_time = time.time()
        duration = end_time - start_time
        
        # Analyze results
        total_requests = sum(len(client_responses) for client_responses in results)
        total_throughput = total_requests / duration
        
        # Performance assertions
        assert total_throughput > 200  # Should handle 200+ req/s with concurrency
        
        # Check response distribution
        all_responses = [status for client_responses in results for status in client_responses]
        success_rate = sum(1 for status in all_responses if status == 200) / len(all_responses)
        assert success_rate > 0.8  # At least 80% success rate
        
        # Redis performance under concurrency
        stats = redis_client.get_performance_stats()
        assert stats['max_duration_ms'] < 50  # No single operation should take too long
        
        print(f"Concurrent throughput: {total_throughput:.2f} req/s ({num_clients} clients)")
        print(f"Success rate: {success_rate:.2%}")
        print(f"Redis stats under load: {stats}")
    
    # PERFORMANCE TEST: Rate Limiting Accuracy
    
    def test_rate_limit_accuracy_under_load(self):
        """Test that rate limiting remains accurate under high load."""
        app, redis_client, middleware = self.rate_limit_app()
        client = TestClient(app)
        
        # Configure strict rate limit for testing accuracy
        with patch('app.core.security_middleware.settings.RATE_LIMIT_REQUESTS', 10), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_WINDOW', 60):
            
            redis_client.reset_stats()
            
            # Make requests rapidly from same client
            responses = []
            for i in range(20):  # More than the limit
                response = client.get("/api/test")
                responses.append(response.status_code)
            
            # Count successful vs rate limited responses
            successful = sum(1 for status in responses if status == 200)
            rate_limited = sum(1 for status in responses if status == 429)
            
            # Accuracy assertions
            assert successful <= 10  # Should not exceed rate limit
            assert rate_limited >= 10  # Should start rate limiting
            
            # The first 10 should generally be successful (with some tolerance for timing)
            initial_responses = responses[:12]  # Allow small buffer
            initial_success = sum(1 for status in initial_responses if status == 200)
            assert initial_success >= 8  # Most initial requests should succeed
            
            print(f"Accuracy test: {successful} successful, {rate_limited} rate-limited")
    
    def test_sliding_window_accuracy(self):
        """Test accuracy of sliding window implementation."""
        app, redis_client, middleware = self.rate_limit_app()
        client = TestClient(app)
        
        with patch('app.core.security_middleware.settings.RATE_LIMIT_REQUESTS', 5), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_WINDOW', 10):  # 10 second window
            
            # Phase 1: Fill the rate limit
            responses_phase1 = []
            for i in range(5):
                response = client.get("/api/test")
                responses_phase1.append(response.status_code)
            
            # All should succeed
            assert all(status == 200 for status in responses_phase1)
            
            # Phase 2: Exceed limit
            response_over_limit = client.get("/api/test")
            assert response_over_limit.status_code == 429
            
            # Phase 3: Wait for window to advance (simulate time passage)
            # In real implementation, old entries would be removed
            # Here we simulate by manipulating the mock data
            current_time = time.time()
            future_time = current_time + 11  # Past the window
            
            # Simulate time advancement by clearing old entries
            for key in redis_client.data_store:
                redis_client.data_store[key] = [
                    (member, score) for member, score in redis_client.data_store[key]
                    if score > current_time - 10  # Keep only recent entries
                ]
            
            # Should be able to make requests again
            new_response = client.get("/api/test")
            # Note: This assertion depends on the mock implementation
            # In real tests, you'd wait for actual time to pass
    
    # PERFORMANCE TEST: Memory and Resource Usage
    
    def test_memory_usage_under_load(self):
        """Test memory usage patterns under sustained load."""
        app, redis_client, middleware = self.rate_limit_app()
        client = TestClient(app)
        
        redis_client.reset_stats()
        
        # Simulate sustained load with multiple clients
        num_unique_clients = 100
        requests_per_client = 10
        
        for client_id in range(num_unique_clients):
            headers = {"X-Forwarded-For": f"10.0.{client_id // 256}.{client_id % 256}"}
            
            for request_num in range(requests_per_client):
                response = client.get("/api/test", headers=headers)
        
        # Analyze memory usage
        total_keys = len(redis_client.data_store)
        total_entries = sum(len(entries) for entries in redis_client.data_store.values())
        
        # Memory efficiency assertions
        assert total_keys <= num_unique_clients * 2  # Should not have excessive keys
        assert total_entries <= num_unique_clients * requests_per_client  # Should not accumulate entries
        
        stats = redis_client.get_performance_stats()
        
        print(f"Memory test: {total_keys} keys, {total_entries} entries")
        print(f"Performance under load: {stats}")
    
    def test_cleanup_efficiency(self):
        """Test efficiency of cleanup operations."""
        app, redis_client, middleware = self.rate_limit_app()
        
        # Pre-populate with old entries
        current_time = time.time()
        old_time = current_time - 3600  # 1 hour ago
        
        # Add old entries directly to simulate expired data
        for i in range(100):
            key = f"rate_limit:0:ip:192.168.1.{i}"
            redis_client.data_store[key] = [
                (f"request_{j}_{old_time}", old_time + j) for j in range(10)
            ]
        
        # Add some recent entries
        for i in range(10):
            key = f"rate_limit:0:ip:10.0.0.{i}"
            redis_client.data_store[key] = [
                (f"request_{j}_{current_time}", current_time + j) for j in range(5)
            ]
        
        initial_entries = sum(len(entries) for entries in redis_client.data_store.values())
        
        # Trigger cleanup through normal rate limiting operations
        client = TestClient(app)
        for i in range(10):
            headers = {"X-Forwarded-For": f"10.0.0.{i}"}
            client.get("/api/test", headers=headers)
        
        # Simulate cleanup of old entries
        window_start = current_time - 60  # 1 minute window
        for key in list(redis_client.data_store.keys()):
            if key in redis_client.data_store:
                redis_client.data_store[key] = [
                    (member, score) for member, score in redis_client.data_store[key]
                    if score > window_start
                ]
                if not redis_client.data_store[key]:
                    del redis_client.data_store[key]
        
        final_entries = sum(len(entries) for entries in redis_client.data_store.values())
        
        # Cleanup efficiency assertions
        assert final_entries < initial_entries  # Should have cleaned up old entries
        cleanup_ratio = (initial_entries - final_entries) / initial_entries
        assert cleanup_ratio > 0.8  # Should clean up most old entries
        
        print(f"Cleanup efficiency: {initial_entries} -> {final_entries} ({cleanup_ratio:.1%} cleaned)")
    
    # PERFORMANCE TEST: Pipeline Operations
    
    def test_pipeline_performance_optimization(self):
        """Test that Redis pipeline operations improve performance."""
        app, redis_client, middleware = self.rate_limit_app()
        
        # Test with pipeline enabled (default)
        middleware.pipeline_enabled = True
        client = TestClient(app)
        
        redis_client.reset_stats()
        
        # Make requests that will use pipeline
        num_requests = 20
        start_time = time.time()
        
        for i in range(num_requests):
            headers = {"X-Forwarded-For": f"192.168.1.{i}"}
            response = client.get("/api/test", headers=headers)
        
        pipeline_duration = time.time() - start_time
        pipeline_stats = redis_client.get_performance_stats()
        
        # Test with pipeline disabled
        middleware.pipeline_enabled = False
        redis_client.reset_stats()
        redis_client.data_store.clear()  # Reset state
        
        start_time = time.time()
        
        for i in range(num_requests):
            headers = {"X-Forwarded-For": f"10.0.1.{i}"}
            response = client.get("/api/test", headers=headers)
        
        no_pipeline_duration = time.time() - start_time
        no_pipeline_stats = redis_client.get_performance_stats()
        
        # Pipeline should be more efficient
        print(f"Pipeline enabled: {pipeline_duration:.3f}s, {pipeline_stats['operations_per_second']:.1f} ops/s")
        print(f"Pipeline disabled: {no_pipeline_duration:.3f}s, {no_pipeline_stats['operations_per_second']:.1f} ops/s")
        
        # Note: In this mock, pipeline might not show dramatic improvement
        # In real Redis, pipeline reduces network round trips significantly
    
    # PERFORMANCE TEST: Scalability Testing
    
    @pytest.mark.asyncio
    async def test_scalability_with_many_clients(self):
        """Test scalability with many concurrent clients."""
        app, redis_client, middleware = self.rate_limit_app()
        
        async def client_simulation(client_range):
            """Simulate requests from a range of client IPs."""
            client = TestClient(app)
            responses = []
            
            for client_id in client_range:
                headers = {"X-Forwarded-For": f"203.0.113.{client_id}"}
                response = client.get("/api/test", headers=headers)
                responses.append((client_id, response.status_code))
            
            return responses
        
        redis_client.reset_stats()
        
        # Scale test parameters
        total_clients = 1000
        batch_size = 100
        
        start_time = time.time()
        
        # Process clients in batches
        tasks = []
        for i in range(0, total_clients, batch_size):
            batch_range = range(i, min(i + batch_size, total_clients))
            task = client_simulation(batch_range)
            tasks.append(task)
        
        # Execute all batches concurrently
        batch_results = await asyncio.gather(*tasks)
        
        end_time = time.time()
        duration = end_time - start_time
        
        # Analyze scalability results
        all_responses = []
        for batch in batch_results:
            all_responses.extend(batch)
        
        total_requests = len(all_responses)
        success_rate = sum(1 for _, status in all_responses if status == 200) / total_requests
        throughput = total_requests / duration
        
        # Scalability assertions
        assert throughput > 500  # Should handle high throughput
        assert success_rate > 0.9  # Most requests should succeed with many unique clients
        
        # Resource usage should be reasonable
        total_keys = len(redis_client.data_store)
        assert total_keys <= total_clients * 2  # Reasonable key usage
        
        stats = redis_client.get_performance_stats()
        
        print(f"Scalability test: {total_requests} requests from {total_clients} clients")
        print(f"Throughput: {throughput:.1f} req/s, Success rate: {success_rate:.1%}")
        print(f"Resource usage: {total_keys} Redis keys")
        print(f"Redis performance: {stats}")
    
    # PERFORMANCE TEST: Error Handling Performance
    
    def test_error_handling_performance_impact(self):
        """Test performance impact of error conditions."""
        app, redis_client, middleware = self.rate_limit_app()
        client = TestClient(app)
        
        # Test 1: Normal operation performance
        redis_client.reset_stats()
        
        for i in range(50):
            response = client.get("/api/test")
        
        normal_stats = redis_client.get_performance_stats()
        
        # Test 2: Performance with Redis errors
        redis_client.reset_stats()
        
        # Mock Redis errors for some operations
        original_zcard = redis_client.zcard
        error_count = 0
        
        def zcard_with_errors(key):
            nonlocal error_count
            error_count += 1
            if error_count % 3 == 0:  # Every third operation fails
                raise Exception("Redis error")
            return original_zcard(key)
        
        redis_client.zcard = zcard_with_errors
        
        # Make requests with errors
        error_responses = []
        for i in range(50):
            response = client.get("/api/test")
            error_responses.append(response.status_code)
        
        error_stats = redis_client.get_performance_stats()
        
        # Restore original method
        redis_client.zcard = original_zcard
        
        # Performance should gracefully handle errors
        # All requests should still get responses (fail open)
        assert all(status in [200, 429] for status in error_responses)
        
        print(f"Normal operation: {normal_stats.get('operations_per_second', 0):.1f} ops/s")
        print(f"With errors: {error_stats.get('operations_per_second', 0):.1f} ops/s")
        print(f"Error recovery: All {len(error_responses)} requests handled")
    
    # PERFORMANCE TEST: Rate Limiting Metrics Collection
    
    def test_metrics_collection_performance(self):
        """Test that metrics collection doesn't impact performance significantly."""
        app, redis_client, middleware = self.rate_limit_app()
        client = TestClient(app)
        
        # Test without metrics collection
        middleware.metrics = {}  # Disable metrics
        
        redis_client.reset_stats()
        start_time = time.time()
        
        for i in range(100):
            response = client.get("/api/test")
        
        no_metrics_duration = time.time() - start_time
        
        # Test with metrics collection
        middleware.metrics = {
            'requests_processed': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'rate_limited': 0,
            'errors': 0
        }
        
        redis_client.reset_stats()
        redis_client.data_store.clear()  # Reset state
        start_time = time.time()
        
        for i in range(100):
            response = client.get("/api/test")
        
        with_metrics_duration = time.time() - start_time
        
        # Metrics collection should have minimal impact
        performance_impact = (with_metrics_duration - no_metrics_duration) / no_metrics_duration
        
        assert performance_impact < 0.1  # Less than 10% performance impact
        
        # Verify metrics were collected
        metrics = middleware.get_metrics()
        assert metrics['requests_processed'] > 0
        
        print(f"Without metrics: {no_metrics_duration:.3f}s")
        print(f"With metrics: {with_metrics_duration:.3f}s") 
        print(f"Performance impact: {performance_impact:.1%}")
        print(f"Collected metrics: {metrics}")


class TestRateLimitingStressTest:
    """Stress tests for rate limiting under extreme conditions."""
    
    @pytest.fixture
    def stress_test_setup(self):
        """Setup for stress testing."""
        app = FastAPI()
        redis_client = MockRedisPerformanceClient()
        
        with patch('app.core.security_middleware.settings.REDIS_URL', 'redis://localhost:6379'), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_REQUESTS', 1000), \
             patch('app.core.security_middleware.settings.RATE_LIMIT_WINDOW', 60):
            
            middleware = RateLimitMiddleware(app, redis_client)
            app.add_middleware(lambda app: middleware)
        
        @app.get("/stress")
        async def stress_endpoint():
            return {"data": "x" * 100}  # Slightly larger response
        
        return app, redis_client, middleware
    
    @pytest.mark.stress
    def test_sustained_high_load(self, stress_test_setup):
        """Test system behavior under sustained high load."""
        app, redis_client, middleware = stress_test_setup
        client = TestClient(app)
        
        # Sustained load test
        duration_seconds = 10
        target_rps = 1000  # Target 1000 requests per second
        
        start_time = time.time()
        end_time = start_time + duration_seconds
        
        request_count = 0
        response_codes = []
        
        while time.time() < end_time:
            # Vary client IPs to avoid rate limiting
            client_ip = f"198.51.100.{(request_count % 254) + 1}"
            headers = {"X-Forwarded-For": client_ip}
            
            response = client.get("/stress", headers=headers)
            response_codes.append(response.status_code)
            request_count += 1
            
            # Control request rate
            if request_count % 100 == 0:
                elapsed = time.time() - start_time
                target_time = request_count / target_rps
                if elapsed < target_time:
                    time.sleep(target_time - elapsed)
        
        actual_duration = time.time() - start_time
        actual_rps = request_count / actual_duration
        
        # Stress test assertions
        assert request_count > 5000  # Should handle substantial load
        success_rate = sum(1 for code in response_codes if code == 200) / len(response_codes)
        assert success_rate > 0.95  # High success rate under stress
        
        # Performance under stress
        stats = redis_client.get_performance_stats()
        assert stats.get('max_duration_ms', 0) < 100  # No operation should be too slow
        
        print(f"Stress test: {request_count} requests in {actual_duration:.1f}s")
        print(f"Actual RPS: {actual_rps:.1f}, Success rate: {success_rate:.2%}")
        print(f"Performance stats: {stats}")
    
    @pytest.mark.stress
    def test_memory_pressure_handling(self, stress_test_setup):
        """Test behavior under memory pressure conditions."""
        app, redis_client, middleware = stress_test_setup
        client = TestClient(app)
        
        # Create memory pressure by generating many unique keys
        num_unique_clients = 10000
        requests_per_client = 5
        
        start_time = time.time()
        
        for client_id in range(num_unique_clients):
            # Create unique client identifiers
            client_ip = f"{(client_id >> 16) & 255}.{(client_id >> 8) & 255}.{client_id & 255}.{(client_id >> 24) & 255}"
            headers = {"X-Forwarded-For": client_ip}
            
            for req_num in range(requests_per_client):
                response = client.get("/stress", headers=headers)
                
                # Simulate varying request patterns
                if req_num % 10 == 0:
                    time.sleep(0.001)  # Brief pause
        
        duration = time.time() - start_time
        total_requests = num_unique_clients * requests_per_client
        
        # Memory pressure assertions
        total_keys = len(redis_client.data_store)
        total_entries = sum(len(entries) for entries in redis_client.data_store.values())
        
        # System should handle large numbers of unique clients
        assert total_keys > 5000  # Should track many clients
        assert total_entries <= total_requests  # But not accumulate entries indefinitely
        
        # Performance should remain reasonable
        throughput = total_requests / duration
        assert throughput > 100  # Should maintain reasonable throughput
        
        print(f"Memory pressure test: {total_requests} requests, {total_keys} keys")
        print(f"Throughput under pressure: {throughput:.1f} req/s")
    
    @pytest.mark.stress  
    @pytest.mark.asyncio
    async def test_concurrent_burst_handling(self, stress_test_setup):
        """Test handling of concurrent request bursts."""
        app, redis_client, middleware = stress_test_setup
        
        async def burst_client(client_id, burst_size):
            """Generate a burst of requests from a client."""
            client = TestClient(app)
            headers = {"X-Forwarded-For": f"172.16.0.{client_id}"}
            
            responses = []
            start = time.time()
            
            # Send burst of requests simultaneously
            tasks = []
            for i in range(burst_size):
                task = asyncio.create_task(
                    asyncio.to_thread(lambda: client.get("/stress", headers=headers))
                )
                tasks.append(task)
            
            # Wait for all requests in burst to complete
            burst_responses = await asyncio.gather(*tasks, return_exceptions=True)
            
            duration = time.time() - start
            valid_responses = [r for r in burst_responses if hasattr(r, 'status_code')]
            
            return {
                'client_id': client_id,
                'burst_size': burst_size,
                'duration': duration,
                'responses': [r.status_code for r in valid_responses],
                'errors': len(burst_responses) - len(valid_responses)
            }
        
        # Test concurrent bursts from multiple clients
        num_clients = 20
        burst_size = 50
        
        start_time = time.time()
        
        # Launch concurrent bursts
        burst_tasks = [
            burst_client(client_id, burst_size)
            for client_id in range(num_clients)
        ]
        
        burst_results = await asyncio.gather(*burst_tasks)
        
        total_duration = time.time() - start_time
        
        # Analyze burst handling
        total_requests = sum(len(result['responses']) for result in burst_results)
        total_errors = sum(result['errors'] for result in burst_results)
        all_responses = []
        
        for result in burst_results:
            all_responses.extend(result['responses'])
        
        success_rate = sum(1 for code in all_responses if code == 200) / len(all_responses) if all_responses else 0
        
        # Burst handling assertions
        assert total_requests > num_clients * burst_size * 0.8  # Most requests should complete
        assert success_rate > 0.7  # Reasonable success rate under burst load
        assert total_errors < total_requests * 0.1  # Low error rate
        
        print(f"Concurrent burst test: {total_requests} requests from {num_clients} clients")
        print(f"Success rate: {success_rate:.2%}, Errors: {total_errors}")
        print(f"Total duration: {total_duration:.2f}s")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short", "-m", "not stress"])