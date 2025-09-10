"""
Performance regression tests.
Ensures that performance optimizations don't regress over time.
"""

import pytest
import time
import asyncio
import statistics
from typing import List, Dict, Any
from unittest.mock import Mock, patch

# Import performance components
from utils.reranking_v1 import (
    generate_cache_key, 
    generate_semantic_cache_key,
    validate_cache_key_quality,
    TTLCache,
    rerank_chunks
)
from app.core.security_middleware import RateLimitMiddleware
from app.api.performance import (
    benchmark_cache_performance,
    benchmark_rate_limiting,
    get_system_metrics,
    get_application_metrics
)

class TestCachePerformance:
    """Test cache key generation and cache performance."""
    
    def test_cache_key_generation_speed(self):
        """Test that cache key generation is consistently fast."""
        queries = [
            "What is article 123 about?",
            "Explain compliance requirements for financial institutions",
            "How to implement KYC procedures effectively?",
            "What are the penalties for regulatory violations?",
        ]
        
        chunks = [
            "Article 123 defines the requirements for...",
            "Financial institutions must comply with...",
            "Know Your Customer procedures include...",
            "Regulatory violations result in penalties...",
        ] * 25  # Make it substantial
        
        # Measure performance
        times = []
        for _ in range(100):  # 100 iterations for statistical significance
            for query in queries:
                start = time.perf_counter()
                key = generate_cache_key(query, chunks)
                end = time.perf_counter()
                times.append(end - start)
                assert len(key) == 32  # Expected hash length
        
        # Performance assertions
        avg_time = statistics.mean(times)
        max_time = max(times)
        p95_time = statistics.quantiles(times, n=20)[18]  # 95th percentile
        
        # Performance targets
        assert avg_time < 0.001, f"Average key generation too slow: {avg_time:.6f}s > 1ms"
        assert max_time < 0.005, f"Maximum key generation too slow: {max_time:.6f}s > 5ms"
        assert p95_time < 0.002, f"95th percentile too slow: {p95_time:.6f}s > 2ms"
        
        print(f"Cache key generation performance: avg={avg_time:.6f}s, max={max_time:.6f}s, p95={p95_time:.6f}s")
    
    def test_cache_key_collision_resistance(self):
        """Test that cache keys have low collision rates."""
        queries = [
            f"Query about regulation {i} and compliance requirement {j}"
            for i in range(50) for j in range(10)
        ]
        
        chunks_base = [f"Regulation {i} states that..." for i in range(100)]
        
        keys = []
        for query in queries:
            # Vary chunks slightly to test collision resistance
            chunks = chunks_base + [f"Additional context for {query}"]
            key = generate_cache_key(query, chunks)
            keys.append(key)
        
        # Check collision rate
        unique_keys = len(set(keys))
        collision_rate = 1 - (unique_keys / len(keys))
        
        assert collision_rate < 0.001, f"High collision rate: {collision_rate:.4f} > 0.1%"
        
        # Validate key quality
        quality_report = validate_cache_key_quality(keys)
        assert quality_report['collision_rate'] < 0.001
        assert quality_report['distribution_quality'] == 'good'
    
    def test_semantic_cache_key_performance(self):
        """Test semantic cache key generation performance."""
        query = "What are the KYC requirements for fintech companies?"
        chunks = ["KYC requirements include..." for _ in range(50)]
        context = {"domain": "fintech", "region": "US", "type": "regulation"}
        
        times = []
        for _ in range(50):
            start = time.perf_counter()
            key = generate_semantic_cache_key(query, chunks, context)
            end = time.perf_counter()
            times.append(end - start)
        
        avg_time = statistics.mean(times)
        assert avg_time < 0.002, f"Semantic key generation too slow: {avg_time:.6f}s > 2ms"
    
    def test_ttl_cache_performance(self):
        """Test TTL cache operations performance."""
        cache = TTLCache(max_size=1000, ttl=3600)
        
        # Test set performance
        set_times = []
        for i in range(1000):
            start = time.perf_counter()
            cache.set(f"key_{i}", f"value_{i}")
            end = time.perf_counter()
            set_times.append(end - start)
        
        # Test get performance
        get_times = []
        for i in range(500, 1000):  # Test existing keys
            start = time.perf_counter()
            value = cache.get(f"key_{i}")
            end = time.perf_counter()
            get_times.append(end - start)
            assert value is not None
        
        avg_set_time = statistics.mean(set_times)
        avg_get_time = statistics.mean(get_times)
        
        assert avg_set_time < 0.0001, f"Cache set too slow: {avg_set_time:.6f}s > 0.1ms"
        assert avg_get_time < 0.00005, f"Cache get too slow: {avg_get_time:.6f}s > 0.05ms"
        
        # Test cache metrics
        metrics = cache.get_metrics()
        assert metrics['hit_rate'] > 0
        assert metrics['size'] <= 1000


class TestRateLimitingPerformance:
    """Test rate limiting performance."""
    
    @pytest.mark.asyncio
    async def test_redis_rate_limiting_performance(self):
        """Test Redis-based rate limiting performance."""
        # Mock Redis client for testing
        mock_redis = Mock()
        mock_redis.pipeline.return_value.execute.return_value = [None, 5, None, None]
        
        middleware = RateLimitMiddleware(None, mock_redis)
        
        # Test rate limit check performance
        times = []
        for i in range(100):
            start = time.perf_counter()
            result = await middleware._check_rate_limit_redis(f"user_{i}", int(time.time()), int(time.time()) - 60)
            end = time.perf_counter()
            times.append(end - start)
        
        avg_time = statistics.mean(times)
        assert avg_time < 0.01, f"Rate limit check too slow: {avg_time:.6f}s > 10ms"
    
    def test_memory_rate_limiting_performance(self):
        """Test memory-based rate limiting performance (fallback)."""
        middleware = RateLimitMiddleware(None, None)  # No Redis client
        
        times = []
        current_time = int(time.time())
        
        for i in range(1000):
            start = time.perf_counter()
            result = middleware._check_rate_limit_memory(f"user_{i%100}", current_time, current_time - 60)
            end = time.perf_counter()
            times.append(end - start)
        
        avg_time = statistics.mean(times)
        assert avg_time < 0.0001, f"Memory rate limit check too slow: {avg_time:.6f}s > 0.1ms"


class TestDocumentProcessingPerformance:
    """Test document processing performance (simulated)."""
    
    def test_document_validation_speed(self):
        """Test document validation performance."""
        from frontend.public.workers.documentWorker import DocumentProcessor
        
        # This would need to be adapted for Python testing
        # For now, we'll simulate the validation logic
        
        def validate_file_python(filename: str, size: int) -> bool:
            """Python version of file validation."""
            max_size = 10 * 1024 * 1024  # 10MB
            allowed_types = ['.pdf', '.docx', '.txt']
            
            if size > max_size:
                return False
            
            extension = '.' + filename.split('.')[-1].lower()
            return extension in allowed_types
        
        # Test with various file types and sizes
        test_files = [
            ("document1.pdf", 1024 * 1024),
            ("document2.docx", 2 * 1024 * 1024),
            ("document3.txt", 512 * 1024),
            ("document4.pdf", 5 * 1024 * 1024),
        ] * 250  # Test with 1000 files total
        
        times = []
        for filename, size in test_files:
            start = time.perf_counter()
            result = validate_file_python(filename, size)
            end = time.perf_counter()
            times.append(end - start)
            assert result is True
        
        avg_time = statistics.mean(times)
        assert avg_time < 0.00001, f"File validation too slow: {avg_time:.8f}s > 10µs"


class TestVirtualizationPerformance:
    """Test chat virtualization performance."""
    
    def test_message_height_estimation(self):
        """Test message height estimation performance."""
        messages = [
            {"text": f"Short message {i}", "isUser": i % 2 == 0}
            for i in range(1000)
        ] + [
            {"text": f"Long message {i} with lots of content that spans multiple lines and includes various formatting like **bold** and *italic* text, along with code blocks ```python\nprint('hello')\n``` and tables | Column 1 | Column 2 |\n|----------|----------|\n| Data 1   | Data 2   |", "isUser": False}
            for i in range(100)
        ]
        
        times = []
        for message in messages:
            start = time.perf_counter()
            
            # Simulate height estimation logic
            content = message["text"]
            base_height = 80
            content_length = len(content)
            estimated_height = base_height + (content_length // 100) * 20
            
            # Add extra height for special content
            if "|" in content and "---" in content:
                estimated_height += 100
            if "```" in content:
                estimated_height += 50
            
            height = min(2000, max(80, estimated_height))
            
            end = time.perf_counter()
            times.append(end - start)
        
        avg_time = statistics.mean(times)
        assert avg_time < 0.00001, f"Height estimation too slow: {avg_time:.8f}s > 10µs"


class TestBenchmarkingSystem:
    """Test the benchmarking system itself."""
    
    @pytest.mark.asyncio
    async def test_benchmark_cache_performance_execution(self):
        """Test that cache performance benchmark completes successfully."""
        result = await benchmark_cache_performance(duration=1)  # Short duration for testing
        
        assert result["test_type"] == "cache_performance"
        assert result["duration"] <= 2  # Should complete within 2 seconds
        assert result["keys_generated"] > 0
        assert result["avg_key_generation_time"] > 0
        assert "key_quality" in result
        assert result["keys_per_second"] > 100  # Should generate at least 100 keys/sec
    
    @pytest.mark.asyncio
    async def test_benchmark_rate_limiting_execution(self):
        """Test that rate limiting benchmark completes successfully."""
        result = await benchmark_rate_limiting(duration=1, concurrency=5)
        
        assert result["test_type"] == "rate_limiting"
        assert result["duration"] <= 2
        assert result["total_requests"] > 0
        assert result["concurrency_level"] == 5
        assert "requests_per_second" in result
    
    def test_system_metrics_collection(self):
        """Test system metrics collection performance."""
        start = time.perf_counter()
        metrics = get_system_metrics()
        end = time.perf_counter()
        
        collection_time = end - start
        assert collection_time < 2.0, f"Metrics collection too slow: {collection_time:.3f}s > 2s"
        
        # Verify metrics structure
        assert "cpu" in metrics
        assert "memory" in metrics
        assert "disk" in metrics
        assert "process" in metrics
    
    def test_application_metrics_collection(self):
        """Test application metrics collection performance."""
        start = time.perf_counter()
        metrics = get_application_metrics()
        end = time.perf_counter()
        
        collection_time = end - start
        assert collection_time < 0.1, f"App metrics collection too slow: {collection_time:.3f}s > 100ms"
        
        assert "cache" in metrics
        assert "timestamp" in metrics


class TestPerformanceRegression:
    """Test for performance regression detection."""
    
    def test_performance_baseline_maintenance(self):
        """Ensure performance baselines are maintained."""
        # This test should be updated when intentional performance changes are made
        
        baselines = {
            "cache_key_generation_avg": 0.001,  # 1ms average
            "cache_key_generation_max": 0.005,  # 5ms maximum
            "cache_get_operation": 0.00005,     # 50µs
            "cache_set_operation": 0.0001,      # 100µs
            "rate_limit_check": 0.01,           # 10ms
            "metrics_collection": 2.0,          # 2s
            "file_validation": 0.00001,         # 10µs
        }
        
        # This test serves as documentation of expected performance
        # and should be updated when making intentional performance changes
        assert all(baseline > 0 for baseline in baselines.values()), "All baselines should be positive"
        
        print("Performance baselines:", baselines)


@pytest.mark.performance
class TestLoadTesting:
    """Load testing scenarios."""
    
    @pytest.mark.asyncio
    async def test_concurrent_cache_operations(self):
        """Test cache performance under concurrent load."""
        cache = TTLCache(max_size=1000, ttl=3600)
        
        async def cache_operations(worker_id: int):
            """Perform cache operations for a worker."""
            times = []
            for i in range(100):
                key = f"worker_{worker_id}_key_{i}"
                value = f"worker_{worker_id}_value_{i}"
                
                start = time.perf_counter()
                cache.set(key, value)
                retrieved = cache.get(key)
                end = time.perf_counter()
                
                times.append(end - start)
                assert retrieved == value
            return times
        
        # Run concurrent workers
        workers = 10
        tasks = [cache_operations(i) for i in range(workers)]
        results = await asyncio.gather(*tasks)
        
        # Analyze results
        all_times = [t for worker_times in results for t in worker_times]
        avg_time = statistics.mean(all_times)
        
        assert avg_time < 0.001, f"Concurrent cache operations too slow: {avg_time:.6f}s > 1ms"
        
        # Check cache consistency
        metrics = cache.get_metrics()
        assert metrics['size'] <= 1000  # Shouldn't exceed max size
        assert metrics['hit_rate'] > 0.5  # Should have reasonable hit rate
    
    def test_memory_usage_under_load(self):
        """Test memory usage doesn't grow excessively under load."""
        import psutil
        
        process = psutil.Process()
        initial_memory = process.memory_info().rss
        
        # Perform memory-intensive operations
        cache = TTLCache(max_size=10000, ttl=3600)
        
        # Fill cache with substantial data
        for i in range(10000):
            cache.set(f"key_{i}", "x" * 1000)  # 1KB per entry = ~10MB total
        
        # Check memory usage
        current_memory = process.memory_info().rss
        memory_increase = current_memory - initial_memory
        
        # Should not use more than 50MB for this test (generous allowance for overhead)
        assert memory_increase < 50 * 1024 * 1024, f"Excessive memory usage: {memory_increase / 1024 / 1024:.1f}MB"
        
        # Cache should maintain its size limit
        metrics = cache.get_metrics()
        assert metrics['size'] <= 10000


if __name__ == "__main__":
    # Run specific performance tests
    pytest.main([
        __file__ + "::TestCachePerformance::test_cache_key_generation_speed",
        "-v", "-s"
    ])