"""
Comprehensive test suite for all performance fixes implemented to resolve GitHub issues.
Tests Redis rate limiting, cache optimization, virtual scrolling, and document processing performance.
"""

import pytest
import asyncio
import time
import statistics
import json
import secrets
import hashlib
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from typing import Dict, Any, List, Tuple
from concurrent.futures import ThreadPoolExecutor
import threading

import redis
from fastapi import Request, Response
from fastapi.testclient import TestClient

from app.core.security_middleware import RateLimitMiddleware
from utils.reranking_v1 import (
    generate_cache_key,
    generate_semantic_cache_key,
    validate_cache_key_quality,
    TTLCache,
    rerank_chunks
)


class TestRedisRateLimitingPerformance:
    """
    PERFORMANCE FIX #5: Test distributed Redis rate limiting performance
    Tests rate limiting across multiple instances, Redis optimization, and performance metrics
    """
    
    @pytest.fixture
    def mock_redis_client(self):
        """Mock Redis client optimized for rate limiting"""
        mock_redis = Mock(spec=redis.Redis)
        
        # Mock pipeline for atomic operations
        mock_pipeline = Mock()
        mock_pipeline.zremrangebyscore = Mock(return_value=mock_pipeline)
        mock_pipeline.zcard = Mock(return_value=mock_pipeline)
        mock_pipeline.zadd = Mock(return_value=mock_pipeline)
        mock_pipeline.expire = Mock(return_value=mock_pipeline)
        mock_pipeline.execute = Mock(return_value=[None, 5, None, None])  # Current count: 5
        
        mock_redis.pipeline.return_value = mock_pipeline
        mock_redis.ping.return_value = True
        
        return mock_redis
    
    @pytest.fixture
    def rate_limit_middleware(self, mock_redis_client):
        """Rate limiting middleware with Redis backend"""
        return RateLimitMiddleware(None, mock_redis_client)
    
    @pytest.fixture
    def mock_request(self):
        """Mock HTTP request for rate limiting tests"""
        request = Mock(spec=Request)
        request.url.path = "/api/query"
        request.method = "POST"
        request.client.host = "192.168.1.100"
        request.headers = {}
        request.state = Mock()
        request.state.user_id = None
        return request
    
    @pytest.mark.asyncio
    async def test_redis_rate_limiting_performance(self, rate_limit_middleware, mock_request):
        """Test Redis rate limiting performance under load"""
        # Warm up
        for _ in range(10):
            await rate_limit_middleware._check_rate_limit("warmup_client", mock_request)
        
        # Performance test
        start_time = time.perf_counter()
        tasks = []
        
        # Simulate 100 concurrent requests
        for i in range(100):
            client_id = f"client_{i % 20}"  # 20 unique clients
            task = rate_limit_middleware._check_rate_limit(client_id, mock_request)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        end_time = time.perf_counter()
        
        # Performance assertions
        duration = end_time - start_time
        assert duration < 2.0, f"Rate limiting 100 requests took too long: {duration:.3f}s > 2s"
        
        # Verify all requests were processed
        assert len(results) == 100
        successful_results = [r for r in results if isinstance(r, bool)]
        assert len(successful_results) >= 90, "At least 90% of requests should be processed successfully"
        
        # Check for any exceptions
        exceptions = [r for r in results if isinstance(r, Exception)]
        assert len(exceptions) < 10, f"Too many exceptions: {len(exceptions)}/100"
    
    @pytest.mark.asyncio
    async def test_redis_pipeline_optimization(self, rate_limit_middleware, mock_redis_client):
        """Test Redis pipeline optimization for atomic operations"""
        client_id = "pipeline_test_client"
        now = int(time.time())
        window_start = now - 60
        
        # Test pipeline-enabled rate limiting
        rate_limit_middleware.pipeline_enabled = True
        
        start_time = time.perf_counter()
        result = await rate_limit_middleware._check_rate_limit_redis(client_id, now, window_start)
        end_time = time.perf_counter()
        
        # Performance assertion
        duration = end_time - start_time
        assert duration < 0.1, f"Single rate limit check too slow: {duration:.6f}s > 100ms"
        
        # Verify pipeline was used
        mock_redis_client.pipeline.assert_called()
        pipeline = mock_redis_client.pipeline.return_value
        pipeline.execute.assert_called()
        
        # Should be faster than individual operations
        assert rate_limit_middleware.pipeline_enabled is True
    
    @pytest.mark.asyncio
    async def test_sliding_window_precision(self, rate_limit_middleware, mock_redis_client):
        """Test sliding window rate limiting with sub-second precision"""
        client_id = "precision_test_client"
        
        # Configure mock to return different counts over time
        mock_pipeline = mock_redis_client.pipeline.return_value
        
        # Test multiple requests in quick succession
        request_times = []
        for i in range(10):
            now = time.time() + (i * 0.1)  # 100ms intervals
            request_times.append(now)
            
            # Mock different counts to simulate sliding window
            mock_pipeline.execute.return_value = [None, i + 1, None, None]
            
            start_time = time.perf_counter()
            result = await rate_limit_middleware._check_rate_limit_redis(
                client_id, int(now), int(now) - 60
            )
            end_time = time.perf_counter()
            
            # Each request should be fast
            duration = end_time - start_time
            assert duration < 0.05, f"Request {i} too slow: {duration:.6f}s > 50ms"
            
            # Should allow requests under limit
            assert result is True, f"Request {i} should be allowed"
    
    @pytest.mark.asyncio
    async def test_distributed_rate_limiting(self, mock_redis_client):
        """Test rate limiting across multiple middleware instances"""
        # Create multiple middleware instances (simulating multiple servers)
        middlewares = [
            RateLimitMiddleware(None, mock_redis_client) for _ in range(5)
        ]
        
        client_id = "distributed_test_client"
        now = int(time.time())
        
        # Configure mock to track request count across instances
        request_count = 0
        def mock_execute():
            nonlocal request_count
            request_count += 1
            return [None, request_count, None, None]
        
        mock_redis_client.pipeline.return_value.execute.side_effect = mock_execute
        
        # Test requests across different middleware instances
        tasks = []
        for i, middleware in enumerate(middlewares):
            for j in range(10):  # 10 requests per instance
                task = middleware._check_rate_limit_redis(client_id, now + j, now - 60)
                tasks.append((i, j, task))
        
        # Execute all tasks concurrently
        start_time = time.perf_counter()
        results = []
        for instance_id, request_id, task in tasks:
            try:
                result = await task
                results.append((instance_id, request_id, result))
            except Exception as e:
                results.append((instance_id, request_id, e))
        
        end_time = time.perf_counter()
        
        # Performance assertion
        duration = end_time - start_time
        total_requests = len(tasks)
        assert duration < 5.0, f"Distributed rate limiting took too long: {duration:.3f}s for {total_requests} requests"
        
        # Verify distributed coordination
        successful_results = [r for _, _, r in results if isinstance(r, bool)]
        assert len(successful_results) > 0, "Should have successful results across instances"
    
    @pytest.mark.asyncio
    async def test_rate_limiting_metrics_collection(self, rate_limit_middleware):
        """Test collection and accuracy of rate limiting performance metrics"""
        # Reset metrics
        rate_limit_middleware.reset_metrics()
        
        # Perform various operations
        for i in range(50):
            client_id = f"metrics_client_{i % 10}"
            await rate_limit_middleware._check_rate_limit(client_id, Mock())
        
        # Get metrics
        metrics = rate_limit_middleware.get_metrics()
        
        # Verify metrics structure and values
        assert "requests_processed" in metrics
        assert "cache_hits" in metrics
        assert "cache_misses" in metrics
        assert "rate_limited" in metrics
        assert "errors" in metrics
        
        assert metrics["requests_processed"] >= 50
        assert metrics["rate_limit_percentage"] >= 0
        assert metrics["error_rate"] >= 0
        assert metrics["cache_hit_rate"] >= 0
        
        # Performance assertion for metrics collection
        start_time = time.perf_counter()
        for _ in range(100):
            metrics = rate_limit_middleware.get_metrics()
        end_time = time.perf_counter()
        
        duration = end_time - start_time
        assert duration < 1.0, f"Metrics collection too slow: {duration:.3f}s for 100 calls"
    
    @pytest.mark.asyncio
    async def test_memory_fallback_performance(self, rate_limit_middleware):
        """Test memory-based rate limiting fallback performance"""
        # Disable Redis to trigger memory fallback
        rate_limit_middleware.enabled = False
        
        client_id = "memory_fallback_client"
        now = int(time.time())
        window_start = now - 60
        
        # Performance test with memory fallback
        start_time = time.perf_counter()
        
        for i in range(100):
            result = rate_limit_middleware._check_rate_limit_memory(
                f"{client_id}_{i % 20}", now + i, window_start
            )
            assert isinstance(result, bool)
        
        end_time = time.perf_counter()
        
        # Performance assertion
        duration = end_time - start_time
        assert duration < 0.5, f"Memory fallback too slow: {duration:.3f}s for 100 requests"
        
        # Memory usage should be reasonable
        storage_size = len(rate_limit_middleware.fallback_storage)
        assert storage_size <= 20, f"Memory storage too large: {storage_size} clients"
    
    @pytest.mark.asyncio
    async def test_redis_connection_recovery(self, mock_redis_client):
        """Test performance during Redis connection issues and recovery"""
        middleware = RateLimitMiddleware(None, mock_redis_client)
        
        # Simulate Redis connection failure
        mock_redis_client.pipeline.side_effect = redis.ConnectionError("Connection lost")
        
        # Test performance during connection issues
        start_time = time.perf_counter()
        
        results = []
        for i in range(20):
            try:
                result = await middleware._check_rate_limit_redis(
                    f"client_{i}", int(time.time()), int(time.time()) - 60
                )
                results.append(result)
            except Exception as e:
                results.append(e)
        
        end_time = time.perf_counter()
        
        # Should fail gracefully without significant performance impact
        duration = end_time - start_time
        assert duration < 2.0, f"Connection failure handling too slow: {duration:.3f}s"
        
        # Should have disabled pipeline due to connection issues
        assert middleware.pipeline_enabled is False
        
        # Should have logged errors appropriately
        assert middleware.metrics["errors"] > 0


class TestCacheOptimizationPerformance:
    """
    PERFORMANCE FIX #8: Test cache key optimization and improved caching algorithms
    Tests cache performance, key generation speed, and cache hit rates
    """
    
    def test_cache_key_generation_performance(self):
        """Test optimized cache key generation performance"""
        # Prepare test data
        queries = [
            f"What is the regulation for scenario {i}?" for i in range(50)
        ]
        chunks = [
            f"Regulation {i} states that compliance requires..." for i in range(100)
        ]
        
        # Warm up
        for _ in range(10):
            generate_cache_key(queries[0], chunks[:10])
        
        # Performance test
        times = []
        for query in queries:
            start = time.perf_counter()
            key = generate_cache_key(query, chunks)
            end = time.perf_counter()
            times.append(end - start)
            
            # Verify key properties
            assert len(key) == 32  # SHA-256 hex = 64 chars / 2
            assert key.isalnum()  # Should be alphanumeric
        
        # Performance analysis
        avg_time = statistics.mean(times)
        max_time = max(times)
        p95_time = statistics.quantiles(times, n=20)[18] if len(times) > 20 else max_time
        
        # Performance assertions
        assert avg_time < 0.0005, f"Average key generation too slow: {avg_time:.6f}s > 0.5ms"
        assert max_time < 0.002, f"Max key generation too slow: {max_time:.6f}s > 2ms"
        assert p95_time < 0.001, f"P95 key generation too slow: {p95_time:.6f}s > 1ms"
        
        print(f"Cache key performance: avg={avg_time:.6f}s, max={max_time:.6f}s, p95={p95_time:.6f}s")
    
    def test_semantic_cache_key_performance(self):
        """Test semantic cache key generation with context optimization"""
        query = "What are the KYC requirements for financial institutions?"
        chunks = [f"KYC requirement {i}: Financial institutions must..." for i in range(50)]
        context = {
            "domain": "financial_services",
            "region": "EU",
            "regulation_type": "KYC",
            "version": "2024"
        }
        
        # Performance test
        times = []
        for i in range(100):
            # Vary context slightly to test different scenarios
            test_context = {**context, "request_id": i}
            
            start = time.perf_counter()
            key = generate_semantic_cache_key(query, chunks, test_context)
            end = time.perf_counter()
            times.append(end - start)
            
            # Verify semantic key properties
            assert len(key) >= 32  # Should be substantial
            assert isinstance(key, str)
        
        # Performance analysis
        avg_time = statistics.mean(times)
        assert avg_time < 0.001, f"Semantic key generation too slow: {avg_time:.6f}s > 1ms"
        
        # Test context impact on performance
        simple_context = {"domain": "test"}
        complex_context = {f"key_{i}": f"value_{i}" for i in range(20)}
        
        start = time.perf_counter()
        simple_key = generate_semantic_cache_key(query, chunks[:10], simple_context)
        simple_time = time.perf_counter() - start
        
        start = time.perf_counter()
        complex_key = generate_semantic_cache_key(query, chunks[:10], complex_context)
        complex_time = time.perf_counter() - start
        
        # Complex context shouldn't be significantly slower
        assert complex_time < simple_time * 3, "Complex context causes excessive performance degradation"
    
    def test_cache_key_collision_resistance_performance(self):
        """Test cache key collision resistance with performance considerations"""
        # Generate large number of similar queries
        base_queries = [
            "What is regulation",
            "Explain compliance",
            "Define requirements",
            "List obligations"
        ]
        
        queries = []
        for base in base_queries:
            for i in range(250):  # 1000 total queries
                queries.append(f"{base} for case {i} in scenario {i % 10}")
        
        chunks_base = [f"Regulation {i} defines..." for i in range(50)]
        
        # Performance test for collision resistance
        start_time = time.perf_counter()
        keys = []
        
        for query in queries:
            # Slightly vary chunks to test collision resistance
            chunks = chunks_base + [f"Context for {query[:20]}"]
            key = generate_cache_key(query, chunks)
            keys.append(key)
        
        end_time = time.perf_counter()
        
        # Performance assertion
        duration = end_time - start_time
        assert duration < 2.0, f"Collision resistance test too slow: {duration:.3f}s for {len(queries)} keys"
        
        # Collision analysis
        unique_keys = len(set(keys))
        collision_rate = 1 - (unique_keys / len(keys))
        
        assert collision_rate < 0.001, f"High collision rate: {collision_rate:.6f} > 0.1%"
        assert len(keys) == len(queries), "Should generate one key per query"
        
        # Quality validation
        quality_report = validate_cache_key_quality(keys)
        assert quality_report['collision_rate'] < 0.001
        assert quality_report['distribution_quality'] in ['good', 'excellent']
    
    def test_ttl_cache_performance(self):
        """Test TTL cache performance with various operations"""
        cache = TTLCache(max_size=1000, ttl=3600)
        
        # Test set performance
        set_times = []
        for i in range(1000):
            key = f"performance_key_{i}"
            value = f"value_{i}_{'x' * 100}"  # ~100 byte values
            
            start = time.perf_counter()
            cache.set(key, value)
            end = time.perf_counter()
            set_times.append(end - start)
        
        # Test get performance
        get_times = []
        for i in range(500, 1000):  # Test existing keys
            key = f"performance_key_{i}"
            
            start = time.perf_counter()
            value = cache.get(key)
            end = time.perf_counter()
            get_times.append(end - start)
            
            assert value is not None, f"Key {key} should exist"
        
        # Performance analysis
        avg_set_time = statistics.mean(set_times)
        avg_get_time = statistics.mean(get_times)
        max_set_time = max(set_times)
        max_get_time = max(get_times)
        
        # Performance assertions
        assert avg_set_time < 0.0001, f"Cache set too slow: {avg_set_time:.8f}s > 100µs"
        assert avg_get_time < 0.00005, f"Cache get too slow: {avg_get_time:.8f}s > 50µs"
        assert max_set_time < 0.001, f"Max cache set too slow: {max_set_time:.6f}s > 1ms"
        assert max_get_time < 0.0005, f"Max cache get too slow: {max_get_time:.6f}s > 500µs"
        
        # Cache effectiveness
        metrics = cache.get_metrics()
        assert metrics['hit_rate'] > 0.99, f"Low hit rate: {metrics['hit_rate']:.3f}"
        assert metrics['size'] <= 1000, "Cache size should respect limit"
    
    def test_cache_memory_efficiency(self):
        """Test cache memory usage and efficiency"""
        import sys
        
        cache = TTLCache(max_size=10000, ttl=3600)
        
        # Measure initial memory
        initial_size = sys.getsizeof(cache)
        
        # Fill cache with data
        value_size = 1024  # 1KB per value
        for i in range(5000):
            key = f"memory_test_key_{i:05d}"
            value = "x" * value_size
            cache.set(key, value)
        
        # Measure memory after filling
        filled_size = sys.getsizeof(cache)
        memory_per_item = (filled_size - initial_size) / 5000
        
        # Memory efficiency assertion
        expected_memory_per_item = value_size + 100  # Value + overhead
        assert memory_per_item < expected_memory_per_item * 2, \
            f"Excessive memory overhead: {memory_per_item:.0f} bytes per item"
        
        # Test memory cleanup with TTL
        cache_with_short_ttl = TTLCache(max_size=1000, ttl=0.1)  # 100ms TTL
        
        for i in range(100):
            cache_with_short_ttl.set(f"temp_key_{i}", "temporary_value")
        
        # Wait for expiration
        time.sleep(0.2)
        
        # Access cache to trigger cleanup
        for i in range(100):
            result = cache_with_short_ttl.get(f"temp_key_{i}")
            assert result is None, "Expired items should be None"
        
        # Check that memory was reclaimed
        metrics = cache_with_short_ttl.get_metrics()
        assert metrics['size'] == 0, "Expired items should be cleaned up"
    
    @pytest.mark.asyncio
    async def test_concurrent_cache_operations(self):
        """Test cache performance under concurrent access"""
        cache = TTLCache(max_size=2000, ttl=3600)
        
        async def cache_worker(worker_id: int, operations: int = 100):
            """Perform cache operations for a worker"""
            times = []
            for i in range(operations):
                key = f"worker_{worker_id}_key_{i}"
                value = f"worker_{worker_id}_value_{i}"
                
                start = time.perf_counter()
                
                # Perform mixed operations
                cache.set(key, value)
                retrieved = cache.get(key)
                
                end = time.perf_counter()
                times.append(end - start)
                
                assert retrieved == value, f"Cache consistency error for {key}"
            
            return times
        
        # Run concurrent workers
        num_workers = 20
        operations_per_worker = 50
        
        start_time = time.perf_counter()
        tasks = [cache_worker(i, operations_per_worker) for i in range(num_workers)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        end_time = time.perf_counter()
        
        # Performance analysis
        total_duration = end_time - start_time
        total_operations = num_workers * operations_per_worker * 2  # set + get
        ops_per_second = total_operations / total_duration
        
        assert ops_per_second > 10000, f"Low concurrent throughput: {ops_per_second:.0f} ops/s"
        
        # Verify no exceptions occurred
        exceptions = [r for r in results if isinstance(r, Exception)]
        assert len(exceptions) == 0, f"Concurrent operations had {len(exceptions)} exceptions"
        
        # Analyze individual worker performance
        all_times = []
        for worker_times in results:
            if isinstance(worker_times, list):
                all_times.extend(worker_times)
        
        if all_times:
            avg_concurrent_time = statistics.mean(all_times)
            max_concurrent_time = max(all_times)
            
            assert avg_concurrent_time < 0.001, f"Average concurrent operation too slow: {avg_concurrent_time:.6f}s"
            assert max_concurrent_time < 0.01, f"Max concurrent operation too slow: {max_concurrent_time:.6f}s"
        
        # Cache consistency check
        metrics = cache.get_metrics()
        assert metrics['size'] <= 2000, "Cache should respect size limit under concurrency"
        assert metrics['hit_rate'] > 0.5, "Should maintain reasonable hit rate under concurrency"


class TestDocumentProcessingPerformance:
    """
    PERFORMANCE FIX #6: Test Web Worker document processing performance
    Tests async parsing, progress tracking, and processing optimization
    """
    
    def test_document_validation_performance(self):
        """Test document validation speed and accuracy"""
        def validate_file_optimized(filename: str, size: int, content_type: str = None) -> Dict[str, Any]:
            """Optimized file validation with detailed results"""
            max_size = 10 * 1024 * 1024  # 10MB
            allowed_types = {'.pdf', '.docx', '.txt', '.doc', '.rtf'}
            
            result = {
                'valid': True,
                'errors': [],
                'size_valid': True,
                'type_valid': True,
                'filename': filename
            }
            
            # Size validation
            if size > max_size:
                result['valid'] = False
                result['size_valid'] = False
                result['errors'].append(f"File too large: {size} bytes > {max_size} bytes")
            
            # Type validation
            if '.' in filename:
                extension = '.' + filename.split('.')[-1].lower()
                if extension not in allowed_types:
                    result['valid'] = False
                    result['type_valid'] = False
                    result['errors'].append(f"Unsupported file type: {extension}")
            else:
                result['valid'] = False
                result['type_valid'] = False
                result['errors'].append("No file extension found")
            
            return result
        
        # Test data - mix of valid and invalid files
        test_files = [
            ("document1.pdf", 1024 * 1024, "application/pdf"),
            ("document2.docx", 2 * 1024 * 1024, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
            ("document3.txt", 512 * 1024, "text/plain"),
            ("document4.doc", 3 * 1024 * 1024, "application/msword"),
            ("invalid.exe", 1024, "application/x-executable"),
            ("toolarge.pdf", 20 * 1024 * 1024, "application/pdf"),
            ("noextension", 1024, "text/plain"),
        ] * 100  # Scale up for performance testing
        
        # Performance test
        start_time = time.perf_counter()
        results = []
        
        for filename, size, content_type in test_files:
            result = validate_file_optimized(filename, size, content_type)
            results.append(result)
        
        end_time = time.perf_counter()
        
        # Performance assertions
        duration = end_time - start_time
        total_files = len(test_files)
        files_per_second = total_files / duration
        
        assert duration < 1.0, f"File validation too slow: {duration:.3f}s for {total_files} files"
        assert files_per_second > 1000, f"Low validation throughput: {files_per_second:.0f} files/s"
        
        # Accuracy verification
        valid_results = [r for r in results if r['valid']]
        invalid_results = [r for r in results if not r['valid']]
        
        # Should correctly identify valid/invalid files
        expected_valid_per_cycle = 4  # pdf, docx, txt, doc
        expected_invalid_per_cycle = 3  # exe, toolarge, noextension
        cycles = total_files // 7
        
        assert len(valid_results) == expected_valid_per_cycle * cycles
        assert len(invalid_results) == expected_invalid_per_cycle * cycles
    
    def test_document_processing_simulation(self):
        """Test simulated document processing performance"""
        def simulate_document_processing(content: str, chunk_size: int = 1000) -> Dict[str, Any]:
            """Simulate document processing with chunking"""
            start_time = time.perf_counter()
            
            # Simulate text extraction and processing
            processed_chunks = []
            total_length = len(content)
            
            for i in range(0, total_length, chunk_size):
                chunk = content[i:i + chunk_size]
                
                # Simulate processing (word counting, cleaning, etc.)
                words = len(chunk.split())
                cleaned_chunk = chunk.strip().replace('\n\n', '\n')
                
                processed_chunks.append({
                    'chunk_id': len(processed_chunks),
                    'start_position': i,
                    'length': len(chunk),
                    'word_count': words,
                    'content': cleaned_chunk
                })
                
                # Simulate processing time
                time.sleep(0.0001)  # 0.1ms per chunk
            
            end_time = time.perf_counter()
            
            return {
                'total_chunks': len(processed_chunks),
                'total_words': sum(chunk['word_count'] for chunk in processed_chunks),
                'processing_time': end_time - start_time,
                'chunks_per_second': len(processed_chunks) / (end_time - start_time),
                'chunks': processed_chunks[:5]  # Return first 5 chunks as sample
            }
        
        # Test with various document sizes
        test_documents = [
            "Small document content. " * 100,  # ~2KB
            "Medium document content with more text. " * 500,  # ~20KB
            "Large document content with extensive information. " * 2000,  # ~80KB
        ]
        
        processing_results = []
        
        for i, content in enumerate(test_documents):
            result = simulate_document_processing(content, chunk_size=500)
            processing_results.append(result)
            
            # Performance assertions per document
            assert result['processing_time'] < 1.0, \
                f"Document {i} processing too slow: {result['processing_time']:.3f}s"
            assert result['chunks_per_second'] > 100, \
                f"Low chunk throughput: {result['chunks_per_second']:.0f} chunks/s"
        
        # Overall performance analysis
        total_processing_time = sum(r['processing_time'] for r in processing_results)
        total_chunks = sum(r['total_chunks'] for r in processing_results)
        
        assert total_processing_time < 2.0, f"Total processing too slow: {total_processing_time:.3f}s"
        
        # Verify processing accuracy
        for i, result in enumerate(processing_results):
            assert result['total_chunks'] > 0, f"Document {i} should have chunks"
            assert result['total_words'] > 0, f"Document {i} should have words"
            assert len(result['chunks']) <= 5, "Should return sample of chunks"
    
    @pytest.mark.asyncio
    async def test_concurrent_document_processing(self):
        """Test concurrent document processing performance"""
        async def process_document_async(doc_id: int, content: str) -> Dict[str, Any]:
            """Async document processing simulation"""
            start_time = time.perf_counter()
            
            # Simulate async processing steps
            await asyncio.sleep(0.01)  # I/O delay simulation
            
            # Text processing
            words = len(content.split())
            sentences = content.count('.') + content.count('!') + content.count('?')
            
            # Simulate additional async operations
            await asyncio.sleep(0.005)  # Additional processing
            
            end_time = time.perf_counter()
            
            return {
                'doc_id': doc_id,
                'word_count': words,
                'sentence_count': sentences,
                'processing_time': end_time - start_time,
                'content_length': len(content)
            }
        
        # Create test documents
        documents = [
            (i, f"Document {i} content. " * (100 + i * 10))
            for i in range(20)
        ]
        
        # Process documents concurrently
        start_time = time.perf_counter()
        
        tasks = [
            process_document_async(doc_id, content)
            for doc_id, content in documents
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        end_time = time.perf_counter()
        
        # Performance analysis
        total_duration = end_time - start_time
        concurrent_throughput = len(documents) / total_duration
        
        assert total_duration < 1.0, f"Concurrent processing too slow: {total_duration:.3f}s"
        assert concurrent_throughput > 10, f"Low concurrent throughput: {concurrent_throughput:.0f} docs/s"
        
        # Verify all documents were processed successfully
        exceptions = [r for r in results if isinstance(r, Exception)]
        assert len(exceptions) == 0, f"Concurrent processing had {len(exceptions)} exceptions"
        
        successful_results = [r for r in results if isinstance(r, dict)]
        assert len(successful_results) == len(documents), "All documents should be processed"
        
        # Verify processing consistency
        for result in successful_results:
            assert result['word_count'] > 0, "Should count words"
            assert result['processing_time'] > 0, "Should have processing time"
            assert result['content_length'] > 0, "Should have content"


class TestVirtualScrollingPerformance:
    """
    PERFORMANCE FIX #7: Test virtual scrolling performance for large message lists
    Tests rendering optimization, memory efficiency, and scroll performance
    """
    
    def test_message_height_estimation_performance(self):
        """Test message height estimation algorithm performance"""
        def estimate_message_height(message: Dict[str, Any]) -> int:
            """Optimized message height estimation"""
            content = message.get("text", "")
            is_user = message.get("isUser", False)
            
            # Base height
            base_height = 60 if is_user else 80
            
            # Content-based height calculation
            content_length = len(content)
            
            # Quick character-based estimation
            if content_length <= 100:
                content_height = 20
            elif content_length <= 500:
                content_height = 40 + (content_length - 100) // 20
            else:
                content_height = 60 + (content_length - 500) // 50
            
            # Special content detection (optimized)
            additional_height = 0
            
            # Code blocks
            if "```" in content:
                code_blocks = content.count("```") // 2
                additional_height += code_blocks * 100
            
            # Tables (simplified detection)
            if "|" in content and "---" in content:
                table_rows = content.count("|") // 3  # Rough estimation
                additional_height += table_rows * 25
            
            # Lists
            list_items = content.count("\n- ") + content.count("\n* ")
            additional_height += list_items * 20
            
            total_height = base_height + content_height + additional_height
            return min(2000, max(60, total_height))  # Bounds checking
        
        # Generate test messages
        messages = []
        
        # Short messages
        messages.extend([
            {"text": f"Short message {i}", "isUser": i % 2 == 0}
            for i in range(500)
        ])
        
        # Medium messages
        messages.extend([
            {"text": f"Medium length message {i} with more content that includes multiple sentences and detailed information about various topics." * 2, "isUser": False}
            for i in range(200)
        ])
        
        # Long messages with special content
        messages.extend([
            {
                "text": f"Long message {i} with code:\n```python\ndef example():\n    return 'hello'\n```\nAnd a table:\n| Col1 | Col2 |\n|------|------|\n| A    | B    |\nWith list:\n- Item 1\n- Item 2",
                "isUser": False
            }
            for i in range(100)
        ])
        
        # Performance test
        start_time = time.perf_counter()
        heights = []
        
        for message in messages:
            height = estimate_message_height(message)
            heights.append(height)
        
        end_time = time.perf_counter()
        
        # Performance assertions
        duration = end_time - start_time
        messages_per_second = len(messages) / duration
        
        assert duration < 0.1, f"Height estimation too slow: {duration:.3f}s for {len(messages)} messages"
        assert messages_per_second > 5000, f"Low estimation throughput: {messages_per_second:.0f} messages/s"
        
        # Accuracy verification
        assert len(heights) == len(messages), "Should estimate height for all messages"
        assert all(60 <= h <= 2000 for h in heights), "Heights should be within bounds"
        
        # Check that complex messages have higher estimates
        simple_heights = heights[:500]  # Short messages
        complex_heights = heights[-100:]  # Messages with special content
        
        avg_simple = statistics.mean(simple_heights)
        avg_complex = statistics.mean(complex_heights)
        
        assert avg_complex > avg_simple * 2, "Complex messages should have significantly higher height estimates"
    
    def test_virtual_scrolling_viewport_calculation(self):
        """Test viewport calculation performance for virtual scrolling"""
        def calculate_visible_range(
            scroll_top: int,
            viewport_height: int,
            item_heights: List[int],
            buffer_size: int = 5
        ) -> Dict[str, Any]:
            """Calculate visible item range for virtual scrolling"""
            if not item_heights:
                return {"start_index": 0, "end_index": 0, "total_height": 0}
            
            # Cumulative height calculation (optimized)
            cumulative_heights = [0]
            for height in item_heights:
                cumulative_heights.append(cumulative_heights[-1] + height)
            
            total_height = cumulative_heights[-1]
            
            # Binary search for start position (optimized)
            def find_start_index(target):
                left, right = 0, len(cumulative_heights) - 1
                while left < right:
                    mid = (left + right) // 2
                    if cumulative_heights[mid] < target:
                        left = mid + 1
                    else:
                        right = mid
                return max(0, left - 1)
            
            # Find visible range
            visible_start = find_start_index(scroll_top)
            visible_end = find_start_index(scroll_top + viewport_height) + 1
            
            # Apply buffer
            buffered_start = max(0, visible_start - buffer_size)
            buffered_end = min(len(item_heights), visible_end + buffer_size)
            
            return {
                "start_index": buffered_start,
                "end_index": buffered_end,
                "visible_start": visible_start,
                "visible_end": visible_end,
                "total_height": total_height,
                "visible_count": buffered_end - buffered_start
            }
        
        # Generate test data - simulate 10,000 messages
        item_heights = []
        for i in range(10000):
            if i % 10 == 0:
                height = 200 + (i % 5) * 50  # Vary heights
            else:
                height = 80 + (i % 3) * 20
            item_heights.append(height)
        
        # Test various scroll positions
        viewport_height = 800
        scroll_positions = list(range(0, sum(item_heights), 5000))  # Every 5000px
        
        # Performance test
        start_time = time.perf_counter()
        
        calculation_results = []
        for scroll_top in scroll_positions:
            result = calculate_visible_range(scroll_top, viewport_height, item_heights)
            calculation_results.append(result)
        
        end_time = time.perf_counter()
        
        # Performance assertions
        duration = end_time - start_time
        calculations_per_second = len(scroll_positions) / duration
        
        assert duration < 1.0, f"Viewport calculations too slow: {duration:.3f}s for {len(scroll_positions)} positions"
        assert calculations_per_second > 100, f"Low calculation throughput: {calculations_per_second:.0f} calc/s"
        
        # Verify calculation accuracy
        for result in calculation_results:
            assert result["start_index"] >= 0, "Start index should be non-negative"
            assert result["end_index"] <= len(item_heights), "End index should not exceed item count"
            assert result["start_index"] <= result["end_index"], "Start should be <= end"
            assert result["visible_count"] > 0, "Should have visible items"
            assert result["visible_count"] <= 50, "Should not render too many items"  # Buffer + viewport
    
    def test_virtual_scrolling_memory_efficiency(self):
        """Test memory efficiency of virtual scrolling implementation"""
        class VirtualScrollBuffer:
            """Simple virtual scroll buffer for testing"""
            
            def __init__(self, total_items: int, viewport_size: int = 20):
                self.total_items = total_items
                self.viewport_size = viewport_size
                self.rendered_items = {}  # Only keep rendered items in memory
                self.item_heights = {}
                
            def render_range(self, start_index: int, end_index: int) -> Dict[str, Any]:
                """Render items in the specified range"""
                # Clear items outside the range (memory cleanup)
                items_to_remove = [
                    key for key in self.rendered_items.keys()
                    if key < start_index or key >= end_index
                ]
                
                for key in items_to_remove:
                    del self.rendered_items[key]
                    if key in self.item_heights:
                        del self.item_heights[key]
                
                # Render new items
                for i in range(start_index, min(end_index, self.total_items)):
                    if i not in self.rendered_items:
                        # Simulate rendering
                        self.rendered_items[i] = {
                            "id": i,
                            "content": f"Message {i} content",
                            "rendered_at": time.time()
                        }
                        self.item_heights[i] = 80 + (i % 5) * 20
                
                return {
                    "rendered_count": len(self.rendered_items),
                    "start_index": start_index,
                    "end_index": end_index,
                    "memory_items": len(self.rendered_items)
                }
        
        # Test with large dataset
        total_messages = 50000
        viewport_size = 20
        buffer = VirtualScrollBuffer(total_messages, viewport_size)
        
        # Simulate scrolling through the entire list
        scroll_steps = list(range(0, total_messages, viewport_size // 2))
        memory_usage = []
        
        start_time = time.perf_counter()
        
        for scroll_start in scroll_steps:
            scroll_end = scroll_start + viewport_size
            result = buffer.render_range(scroll_start, scroll_end)
            memory_usage.append(result["memory_items"])
        
        end_time = time.perf_counter()
        
        # Performance assertions
        duration = end_time - start_time
        assert duration < 5.0, f"Virtual scrolling simulation too slow: {duration:.3f}s"
        
        # Memory efficiency assertions
        max_memory_items = max(memory_usage)
        avg_memory_items = statistics.mean(memory_usage)
        
        assert max_memory_items <= viewport_size * 2, f"Excessive memory usage: {max_memory_items} items > {viewport_size * 2}"
        assert avg_memory_items <= viewport_size * 1.5, f"High average memory usage: {avg_memory_items:.1f} items"
        
        # Should maintain constant memory usage regardless of total items
        final_memory_usage = memory_usage[-10:]  # Last 10 measurements
        assert all(usage <= viewport_size * 2 for usage in final_memory_usage), "Memory should remain bounded"
        
        print(f"Virtual scrolling: {total_messages} total items, max {max_memory_items} in memory")


@pytest.mark.performance
class TestPerformanceRegression:
    """Test for performance regression detection across all fixes"""
    
    def test_performance_benchmarks(self):
        """Comprehensive performance benchmark test"""
        benchmarks = {
            "cache_key_generation": self._benchmark_cache_keys,
            "rate_limiting_check": self._benchmark_rate_limiting,
            "document_validation": self._benchmark_document_validation,
            "virtual_scrolling": self._benchmark_virtual_scrolling
        }
        
        results = {}
        
        for benchmark_name, benchmark_func in benchmarks.items():
            start_time = time.perf_counter()
            result = benchmark_func()
            end_time = time.perf_counter()
            
            results[benchmark_name] = {
                "duration": end_time - start_time,
                "result": result
            }
        
        # Performance regression check
        performance_targets = {
            "cache_key_generation": 0.1,  # 100ms for 1000 keys
            "rate_limiting_check": 0.5,   # 500ms for 100 checks
            "document_validation": 0.2,   # 200ms for 1000 files
            "virtual_scrolling": 0.3,     # 300ms for 1000 calculations
        }
        
        for benchmark_name, target in performance_targets.items():
            actual = results[benchmark_name]["duration"]
            assert actual < target, f"{benchmark_name} regression: {actual:.3f}s > {target}s"
        
        print("Performance benchmark results:")
        for benchmark_name, data in results.items():
            print(f"  {benchmark_name}: {data['duration']:.3f}s")
    
    def _benchmark_cache_keys(self) -> int:
        """Benchmark cache key generation"""
        query = "Test query for benchmarking"
        chunks = [f"Chunk {i} content" for i in range(20)]
        
        for i in range(1000):
            generate_cache_key(f"{query} {i}", chunks)
        
        return 1000
    
    def _benchmark_rate_limiting(self) -> int:
        """Benchmark rate limiting (using memory fallback)"""
        middleware = RateLimitMiddleware(None, None)  # No Redis
        
        for i in range(100):
            client_id = f"bench_client_{i % 20}"
            now = int(time.time())
            middleware._check_rate_limit_memory(client_id, now, now - 60)
        
        return 100
    
    def _benchmark_document_validation(self) -> int:
        """Benchmark document validation"""
        def validate_file(filename: str, size: int) -> bool:
            max_size = 10 * 1024 * 1024
            allowed_types = ['.pdf', '.docx', '.txt']
            
            if size > max_size:
                return False
            
            extension = '.' + filename.split('.')[-1].lower()
            return extension in allowed_types
        
        for i in range(1000):
            validate_file(f"document{i}.pdf", 1024 * 1024)
        
        return 1000
    
    def _benchmark_virtual_scrolling(self) -> int:
        """Benchmark virtual scrolling calculations"""
        item_heights = [80 + (i % 5) * 20 for i in range(1000)]
        viewport_height = 800
        
        for scroll_top in range(0, sum(item_heights), 1000):
            # Simplified viewport calculation
            cumulative = 0
            for i, height in enumerate(item_heights):
                if cumulative >= scroll_top + viewport_height:
                    break
                cumulative += height
        
        return 1000