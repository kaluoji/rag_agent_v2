"""
Performance monitoring and benchmarking API endpoints.
Provides real-time performance metrics and benchmark results.
"""

import time
import asyncio
import psutil
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends
from pydantic import BaseModel
from contextlib import asynccontextmanager

# Import performance components
from app.core.security_middleware import RateLimitMiddleware
from utils.reranking_v1 import reranking_cache, validate_cache_key_quality

logger = logging.getLogger(__name__)

# Performance monitoring router
performance_router = APIRouter(prefix="/performance", tags=["Performance"])

# Performance metrics storage
performance_metrics = {
    "system": {},
    "application": {},
    "benchmarks": {},
    "last_updated": None
}

class BenchmarkRequest(BaseModel):
    test_type: str
    duration_seconds: Optional[int] = 30
    concurrency_level: Optional[int] = 10
    test_data_size: Optional[str] = "medium"  # small, medium, large

class PerformanceReport(BaseModel):
    timestamp: datetime
    system_metrics: Dict[str, Any]
    application_metrics: Dict[str, Any]
    benchmark_results: Optional[Dict[str, Any]] = None
    recommendations: List[str]

@asynccontextmanager
async def performance_timer(operation_name: str):
    """Context manager for timing operations."""
    start_time = time.perf_counter()
    start_memory = psutil.Process().memory_info().rss
    
    try:
        yield
    finally:
        end_time = time.perf_counter()
        end_memory = psutil.Process().memory_info().rss
        
        duration = end_time - start_time
        memory_diff = end_memory - start_memory
        
        logger.info(f"Operation '{operation_name}' took {duration:.4f}s, memory delta: {memory_diff:,} bytes")

def get_system_metrics() -> Dict[str, Any]:
    """Collect comprehensive system performance metrics."""
    try:
        # CPU metrics
        cpu_percent = psutil.cpu_percent(interval=1, percpu=True)
        cpu_freq = psutil.cpu_freq()
        cpu_count = psutil.cpu_count()
        
        # Memory metrics
        memory = psutil.virtual_memory()
        swap = psutil.swap_memory()
        
        # Disk metrics
        disk_usage = psutil.disk_usage('/')
        disk_io = psutil.disk_io_counters()
        
        # Network metrics
        network_io = psutil.net_io_counters()
        
        # Process metrics
        process = psutil.Process()
        process_memory = process.memory_info()
        process_cpu = process.cpu_percent()
        
        return {
            "timestamp": datetime.now(),
            "cpu": {
                "percent_per_core": cpu_percent,
                "percent_total": sum(cpu_percent) / len(cpu_percent),
                "frequency": {
                    "current": cpu_freq.current if cpu_freq else None,
                    "min": cpu_freq.min if cpu_freq else None,
                    "max": cpu_freq.max if cpu_freq else None
                },
                "count": {
                    "physical": cpu_count,
                    "logical": psutil.cpu_count(logical=True)
                }
            },
            "memory": {
                "total": memory.total,
                "available": memory.available,
                "percent": memory.percent,
                "used": memory.used,
                "free": memory.free,
                "swap": {
                    "total": swap.total,
                    "used": swap.used,
                    "percent": swap.percent
                }
            },
            "disk": {
                "total": disk_usage.total,
                "used": disk_usage.used,
                "free": disk_usage.free,
                "percent": (disk_usage.used / disk_usage.total) * 100,
                "io": {
                    "read_count": disk_io.read_count if disk_io else 0,
                    "write_count": disk_io.write_count if disk_io else 0,
                    "read_bytes": disk_io.read_bytes if disk_io else 0,
                    "write_bytes": disk_io.write_bytes if disk_io else 0
                }
            },
            "network": {
                "bytes_sent": network_io.bytes_sent,
                "bytes_recv": network_io.bytes_recv,
                "packets_sent": network_io.packets_sent,
                "packets_recv": network_io.packets_recv
            },
            "process": {
                "memory": {
                    "rss": process_memory.rss,
                    "vms": process_memory.vms,
                    "percent": process.memory_percent()
                },
                "cpu_percent": process_cpu,
                "threads": process.num_threads(),
                "open_files": len(process.open_files()),
                "connections": len(process.connections())
            }
        }
    except Exception as e:
        logger.error(f"Error collecting system metrics: {e}")
        return {"error": str(e), "timestamp": datetime.now()}

def get_application_metrics() -> Dict[str, Any]:
    """Collect application-specific performance metrics."""
    try:
        # Cache metrics
        cache_metrics = reranking_cache.get_metrics() if reranking_cache else {}
        
        # Rate limiting metrics (if available)
        rate_limit_metrics = {}
        # This would need to be injected or accessed globally
        
        return {
            "timestamp": datetime.now(),
            "cache": {
                "reranking": cache_metrics,
                "optimization_suggestions": reranking_cache.optimize_cache_size() if reranking_cache else {}
            },
            "rate_limiting": rate_limit_metrics,
            "version": "2.0.0",
            "uptime_seconds": time.time()  # Simplified uptime
        }
    except Exception as e:
        logger.error(f"Error collecting application metrics: {e}")
        return {"error": str(e), "timestamp": datetime.now()}

async def benchmark_rate_limiting(duration: int = 30, concurrency: int = 10) -> Dict[str, Any]:
    """Benchmark rate limiting performance."""
    async def make_request():
        # Simulate a request that would hit rate limiting
        await asyncio.sleep(0.01)  # Simulate processing time
        return {"status": "success", "timestamp": time.time()}
    
    start_time = time.time()
    results = []
    errors = []
    
    # Run concurrent requests for the specified duration
    tasks = []
    while time.time() - start_time < duration:
        # Create batch of concurrent requests
        batch = [make_request() for _ in range(concurrency)]
        batch_results = await asyncio.gather(*batch, return_exceptions=True)
        
        for result in batch_results:
            if isinstance(result, Exception):
                errors.append(str(result))
            else:
                results.append(result)
        
        await asyncio.sleep(0.1)  # Small delay between batches
    
    total_time = time.time() - start_time
    
    return {
        "test_type": "rate_limiting",
        "duration": total_time,
        "total_requests": len(results) + len(errors),
        "successful_requests": len(results),
        "failed_requests": len(errors),
        "requests_per_second": len(results) / total_time,
        "error_rate": len(errors) / (len(results) + len(errors)) if (len(results) + len(errors)) > 0 else 0,
        "concurrency_level": concurrency
    }

async def benchmark_cache_performance(duration: int = 30) -> Dict[str, Any]:
    """Benchmark cache key generation and lookup performance."""
    from utils.reranking_v1 import generate_cache_key, generate_semantic_cache_key
    
    # Test data
    test_queries = [
        "What is the article 123 about?",
        "Explain the compliance requirements",
        "How do I implement KYC procedures?",
        "What are the penalties for non-compliance?",
        "Describe the regulatory framework"
    ]
    
    test_chunks = [
        "Article 123: This article defines the basic compliance requirements...",
        "The regulatory framework establishes comprehensive guidelines...",
        "Know Your Customer (KYC) procedures must be implemented...",
        "Penalties for non-compliance include monetary fines...",
        "The compliance officer is responsible for..."
    ] * 20  # Create larger dataset
    
    # Benchmark key generation
    start_time = time.time()
    key_generation_times = []
    keys_generated = []
    
    iterations = 0
    while time.time() - start_time < duration:
        for query in test_queries:
            # Time standard key generation
            key_start = time.perf_counter()
            key = generate_cache_key(query, test_chunks)
            key_time = time.perf_counter() - key_start
            
            key_generation_times.append(key_time)
            keys_generated.append(key)
            iterations += 1
    
    total_time = time.time() - start_time
    
    # Analyze key quality
    key_quality = validate_cache_key_quality(keys_generated)
    
    return {
        "test_type": "cache_performance",
        "duration": total_time,
        "iterations": iterations,
        "keys_generated": len(keys_generated),
        "avg_key_generation_time": sum(key_generation_times) / len(key_generation_times),
        "min_key_generation_time": min(key_generation_times),
        "max_key_generation_time": max(key_generation_times),
        "keys_per_second": len(keys_generated) / total_time,
        "key_quality": key_quality,
        "test_data": {
            "queries": len(test_queries),
            "chunks": len(test_chunks),
            "avg_chunk_size": sum(len(chunk) for chunk in test_chunks) / len(test_chunks)
        }
    }

async def benchmark_document_processing(test_data_size: str = "medium") -> Dict[str, Any]:
    """Benchmark document processing performance."""
    # Create test data based on size
    size_configs = {
        "small": {"files": 5, "size_each": 1024},
        "medium": {"files": 20, "size_each": 10240},
        "large": {"files": 100, "size_each": 102400}
    }
    
    config = size_configs.get(test_data_size, size_configs["medium"])
    
    # Simulate document processing
    start_time = time.time()
    processing_times = []
    
    for i in range(config["files"]):
        file_start = time.perf_counter()
        
        # Simulate file processing (parsing, validation, etc.)
        await asyncio.sleep(0.001 * config["size_each"] / 1024)  # Simulate processing time
        
        file_time = time.perf_counter() - file_start
        processing_times.append(file_time)
    
    total_time = time.time() - start_time
    
    return {
        "test_type": "document_processing",
        "test_data_size": test_data_size,
        "duration": total_time,
        "files_processed": len(processing_times),
        "avg_processing_time": sum(processing_times) / len(processing_times),
        "min_processing_time": min(processing_times),
        "max_processing_time": max(processing_times),
        "files_per_second": len(processing_times) / total_time,
        "throughput_mb_per_second": (config["files"] * config["size_each"]) / (1024 * 1024) / total_time
    }

def generate_recommendations(metrics: Dict[str, Any]) -> List[str]:
    """Generate performance recommendations based on metrics."""
    recommendations = []
    
    try:
        # System recommendations
        if "system" in metrics:
            system = metrics["system"]
            
            if system.get("cpu", {}).get("percent_total", 0) > 80:
                recommendations.append("High CPU usage detected. Consider scaling horizontally or optimizing CPU-intensive operations.")
            
            if system.get("memory", {}).get("percent", 0) > 85:
                recommendations.append("High memory usage detected. Consider increasing memory or implementing memory optimizations.")
            
            if system.get("disk", {}).get("percent", 0) > 90:
                recommendations.append("Disk space is critically low. Clean up unnecessary files or expand storage.")
        
        # Application recommendations
        if "application" in metrics:
            app = metrics["application"]
            
            # Cache recommendations
            cache_metrics = app.get("cache", {}).get("reranking", {})
            if cache_metrics.get("hit_rate", 0) < 0.5:
                recommendations.append("Low cache hit rate detected. Consider increasing cache size or TTL.")
            
            if cache_metrics.get("utilization", 0) > 0.9:
                recommendations.append("Cache utilization is high. Consider increasing cache size.")
        
        # Benchmark recommendations
        if "benchmarks" in metrics:
            benchmarks = metrics["benchmarks"]
            
            for benchmark_name, results in benchmarks.items():
                if benchmark_name == "cache_performance":
                    if results.get("avg_key_generation_time", 0) > 0.001:  # 1ms
                        recommendations.append("Cache key generation is slow. Consider optimizing the key generation algorithm.")
                
                if benchmark_name == "rate_limiting":
                    if results.get("error_rate", 0) > 0.1:  # 10%
                        recommendations.append("High error rate in rate limiting. Check rate limit configuration.")
        
        if not recommendations:
            recommendations.append("System performance is within acceptable limits.")
        
    except Exception as e:
        logger.error(f"Error generating recommendations: {e}")
        recommendations.append("Unable to generate recommendations due to metrics processing error.")
    
    return recommendations

@performance_router.get("/metrics", response_model=PerformanceReport)
async def get_performance_metrics():
    """Get comprehensive performance metrics."""
    try:
        async with performance_timer("metrics_collection"):
            system_metrics = get_system_metrics()
            application_metrics = get_application_metrics()
            
            # Update global metrics
            performance_metrics["system"] = system_metrics
            performance_metrics["application"] = application_metrics
            performance_metrics["last_updated"] = datetime.now()
            
            recommendations = generate_recommendations({
                "system": system_metrics,
                "application": application_metrics,
                "benchmarks": performance_metrics.get("benchmarks", {})
            })
            
            return PerformanceReport(
                timestamp=datetime.now(),
                system_metrics=system_metrics,
                application_metrics=application_metrics,
                recommendations=recommendations
            )
    
    except Exception as e:
        logger.error(f"Error collecting performance metrics: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to collect metrics: {str(e)}")

@performance_router.post("/benchmark")
async def run_benchmark(
    request: BenchmarkRequest,
    background_tasks: BackgroundTasks
):
    """Run performance benchmarks."""
    try:
        benchmark_result = None
        
        if request.test_type == "rate_limiting":
            benchmark_result = await benchmark_rate_limiting(
                duration=request.duration_seconds or 30,
                concurrency=request.concurrency_level or 10
            )
        
        elif request.test_type == "cache_performance":
            benchmark_result = await benchmark_cache_performance(
                duration=request.duration_seconds or 30
            )
        
        elif request.test_type == "document_processing":
            benchmark_result = await benchmark_document_processing(
                test_data_size=request.test_data_size or "medium"
            )
        
        elif request.test_type == "comprehensive":
            # Run all benchmarks
            results = {}
            results["rate_limiting"] = await benchmark_rate_limiting(15, 5)
            results["cache_performance"] = await benchmark_cache_performance(15)
            results["document_processing"] = await benchmark_document_processing("medium")
            benchmark_result = results
        
        else:
            raise HTTPException(status_code=400, detail=f"Unknown benchmark type: {request.test_type}")
        
        # Store benchmark results
        performance_metrics["benchmarks"][request.test_type] = {
            "result": benchmark_result,
            "timestamp": datetime.now(),
            "request_params": request.dict()
        }
        
        return {
            "status": "completed",
            "benchmark_type": request.test_type,
            "results": benchmark_result,
            "timestamp": datetime.now()
        }
    
    except Exception as e:
        logger.error(f"Error running benchmark: {e}")
        raise HTTPException(status_code=500, detail=f"Benchmark failed: {str(e)}")

@performance_router.get("/health")
async def health_check():
    """Quick health check endpoint."""
    try:
        start_time = time.perf_counter()
        
        # Basic system checks
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        
        response_time = time.perf_counter() - start_time
        
        status = "healthy"
        issues = []
        
        if memory.percent > 90:
            status = "warning"
            issues.append("high_memory_usage")
        
        if disk.percent > 95:
            status = "critical"
            issues.append("low_disk_space")
        
        return {
            "status": status,
            "response_time_ms": response_time * 1000,
            "memory_usage_percent": memory.percent,
            "disk_usage_percent": disk.percent,
            "issues": issues,
            "timestamp": datetime.now()
        }
    
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now()
        }

@performance_router.get("/cache/stats")
async def get_cache_stats():
    """Get detailed cache statistics."""
    try:
        if not reranking_cache:
            return {"error": "Cache not available"}
        
        metrics = reranking_cache.get_metrics()
        optimization = reranking_cache.optimize_cache_size()
        
        return {
            "metrics": metrics,
            "optimization": optimization,
            "timestamp": datetime.now()
        }
    
    except Exception as e:
        logger.error(f"Error getting cache stats: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get cache stats: {str(e)}")

@performance_router.post("/cache/clear")
async def clear_cache():
    """Clear the application cache."""
    try:
        if reranking_cache:
            reranking_cache.clear()
            return {
                "status": "success",
                "message": "Cache cleared successfully",
                "timestamp": datetime.now()
            }
        else:
            return {
                "status": "error",
                "message": "Cache not available"
            }
    
    except Exception as e:
        logger.error(f"Error clearing cache: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to clear cache: {str(e)}")