"""
Health checks and monitoring for the RAG Agent application.
Provides comprehensive health monitoring for all system components.
"""

import time
import asyncio
import logging
from typing import Dict, Any, List, Optional
from enum import Enum
from dataclasses import dataclass
from fastapi import HTTPException
import redis
import openai
from supabase import create_client, Client
from app.core.config import settings

logger = logging.getLogger(__name__)

class HealthStatus(Enum):
    """Health check status enum"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"

@dataclass
class HealthCheck:
    """Health check result"""
    name: str
    status: HealthStatus
    message: str
    response_time: float
    details: Optional[Dict[str, Any]] = None

class HealthMonitor:
    """Comprehensive health monitoring system"""
    
    def __init__(self):
        self.checks: Dict[str, callable] = {
            "database": self._check_database,
            "redis": self._check_redis,
            "openai": self._check_openai,
            "disk_space": self._check_disk_space,
            "memory": self._check_memory,
            "dependencies": self._check_dependencies
        }
    
    async def check_health(self, include_details: bool = False) -> Dict[str, Any]:
        """Run all health checks"""
        start_time = time.time()
        results = {}
        
        # Run all checks concurrently
        check_tasks = []
        for check_name, check_func in self.checks.items():
            task = asyncio.create_task(
                self._run_check(check_name, check_func),
                name=check_name
            )
            check_tasks.append(task)
        
        # Wait for all checks to complete
        check_results = await asyncio.gather(*check_tasks, return_exceptions=True)
        
        # Process results
        overall_status = HealthStatus.HEALTHY
        healthy_count = 0
        degraded_count = 0
        unhealthy_count = 0
        
        for i, result in enumerate(check_results):
            check_name = list(self.checks.keys())[i]
            
            if isinstance(result, Exception):
                check_result = HealthCheck(
                    name=check_name,
                    status=HealthStatus.UNHEALTHY,
                    message=f"Health check failed: {str(result)}",
                    response_time=0.0
                )
            else:
                check_result = result
            
            # Update overall status
            if check_result.status == HealthStatus.UNHEALTHY:
                overall_status = HealthStatus.UNHEALTHY
                unhealthy_count += 1
            elif check_result.status == HealthStatus.DEGRADED:
                if overall_status == HealthStatus.HEALTHY:
                    overall_status = HealthStatus.DEGRADED
                degraded_count += 1
            else:
                healthy_count += 1
            
            # Add to results
            result_data = {
                "status": check_result.status.value,
                "message": check_result.message,
                "response_time": check_result.response_time
            }
            
            if include_details and check_result.details:
                result_data["details"] = check_result.details
            
            results[check_name] = result_data
        
        total_time = time.time() - start_time
        
        return {
            "status": overall_status.value,
            "timestamp": time.time(),
            "total_checks": len(self.checks),
            "healthy": healthy_count,
            "degraded": degraded_count,
            "unhealthy": unhealthy_count,
            "total_time": round(total_time, 3),
            "checks": results
        }
    
    async def _run_check(self, name: str, check_func: callable) -> HealthCheck:
        """Run a single health check with timeout"""
        start_time = time.time()
        
        try:
            # Run check with timeout
            result = await asyncio.wait_for(
                check_func(),
                timeout=30.0  # 30 second timeout
            )
            response_time = time.time() - start_time
            
            if result is None:
                return HealthCheck(
                    name=name,
                    status=HealthStatus.HEALTHY,
                    message="Check passed",
                    response_time=response_time
                )
            
            return result
            
        except asyncio.TimeoutError:
            return HealthCheck(
                name=name,
                status=HealthStatus.UNHEALTHY,
                message="Health check timed out",
                response_time=30.0
            )
        except Exception as e:
            response_time = time.time() - start_time
            return HealthCheck(
                name=name,
                status=HealthStatus.UNHEALTHY,
                message=f"Health check failed: {str(e)}",
                response_time=response_time
            )
    
    async def _check_database(self) -> HealthCheck:
        """Check Supabase database connectivity"""
        try:
            supabase: Client = create_client(settings.supabase_url, settings.supabase_key)
            
            # Try a simple query
            start_time = time.time()
            result = supabase.table("documentacion_regulatoria").select("*").limit(1).execute()
            response_time = time.time() - start_time
            
            if result.data is not None:
                return HealthCheck(
                    name="database",
                    status=HealthStatus.HEALTHY,
                    message="Database connection healthy",
                    response_time=response_time,
                    details={"rows_available": len(result.data)}
                )
            else:
                return HealthCheck(
                    name="database",
                    status=HealthStatus.DEGRADED,
                    message="Database accessible but no data returned",
                    response_time=response_time
                )
        
        except Exception as e:
            return HealthCheck(
                name="database",
                status=HealthStatus.UNHEALTHY,
                message=f"Database check failed: {str(e)}",
                response_time=0.0
            )
    
    async def _check_redis(self) -> HealthCheck:
        """Check Redis connectivity"""
        try:
            start_time = time.time()
            
            redis_client = redis.from_url(
                settings.REDIS_URL,
                password=settings.REDIS_PASSWORD,
                db=settings.REDIS_DB
            )
            
            # Test basic operations
            test_key = "health_check"
            redis_client.set(test_key, "test_value", ex=60)
            value = redis_client.get(test_key)
            redis_client.delete(test_key)
            
            response_time = time.time() - start_time
            
            if value == b"test_value":
                # Get Redis info
                info = redis_client.info()
                
                return HealthCheck(
                    name="redis",
                    status=HealthStatus.HEALTHY,
                    message="Redis connection healthy",
                    response_time=response_time,
                    details={
                        "version": info.get("redis_version"),
                        "used_memory": info.get("used_memory_human"),
                        "connected_clients": info.get("connected_clients")
                    }
                )
            else:
                return HealthCheck(
                    name="redis",
                    status=HealthStatus.DEGRADED,
                    message="Redis connection degraded",
                    response_time=response_time
                )
        
        except Exception as e:
            return HealthCheck(
                name="redis",
                status=HealthStatus.DEGRADED,  # Redis is not critical
                message=f"Redis check failed: {str(e)}",
                response_time=0.0
            )
    
    async def _check_openai(self) -> HealthCheck:
        """Check OpenAI API connectivity"""
        try:
            start_time = time.time()
            
            client = openai.OpenAI(api_key=settings.openai_api_key)
            
            # Test with a simple completion
            response = client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[{"role": "user", "content": "Hello"}],
                max_tokens=5
            )
            
            response_time = time.time() - start_time
            
            if response.choices:
                return HealthCheck(
                    name="openai",
                    status=HealthStatus.HEALTHY,
                    message="OpenAI API healthy",
                    response_time=response_time,
                    details={"model": response.model}
                )
            else:
                return HealthCheck(
                    name="openai",
                    status=HealthStatus.DEGRADED,
                    message="OpenAI API accessible but no response",
                    response_time=response_time
                )
        
        except Exception as e:
            return HealthCheck(
                name="openai",
                status=HealthStatus.UNHEALTHY,
                message=f"OpenAI API check failed: {str(e)}",
                response_time=0.0
            )
    
    async def _check_disk_space(self) -> HealthCheck:
        """Check disk space availability"""
        try:
            import shutil
            
            start_time = time.time()
            
            # Check disk space for reports directory
            total, used, free = shutil.disk_usage(settings.REPORTS_DIR)
            
            response_time = time.time() - start_time
            
            # Convert to human readable
            def humanize_bytes(bytes_val):
                for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
                    if bytes_val < 1024.0:
                        return f"{bytes_val:.1f} {unit}"
                    bytes_val /= 1024.0
                return f"{bytes_val:.1f} PB"
            
            free_percentage = (free / total) * 100
            
            if free_percentage < 5:
                status = HealthStatus.UNHEALTHY
                message = f"Disk space critically low: {free_percentage:.1f}% free"
            elif free_percentage < 15:
                status = HealthStatus.DEGRADED
                message = f"Disk space low: {free_percentage:.1f}% free"
            else:
                status = HealthStatus.HEALTHY
                message = f"Disk space healthy: {free_percentage:.1f}% free"
            
            return HealthCheck(
                name="disk_space",
                status=status,
                message=message,
                response_time=response_time,
                details={
                    "total": humanize_bytes(total),
                    "used": humanize_bytes(used),
                    "free": humanize_bytes(free),
                    "free_percentage": round(free_percentage, 1)
                }
            )
        
        except Exception as e:
            return HealthCheck(
                name="disk_space",
                status=HealthStatus.DEGRADED,
                message=f"Disk space check failed: {str(e)}",
                response_time=0.0
            )
    
    async def _check_memory(self) -> HealthCheck:
        """Check memory usage"""
        try:
            import psutil
            
            start_time = time.time()
            
            # Get memory info
            memory = psutil.virtual_memory()
            
            response_time = time.time() - start_time
            
            used_percentage = memory.percent
            
            if used_percentage > 90:
                status = HealthStatus.UNHEALTHY
                message = f"Memory usage critically high: {used_percentage:.1f}%"
            elif used_percentage > 75:
                status = HealthStatus.DEGRADED
                message = f"Memory usage high: {used_percentage:.1f}%"
            else:
                status = HealthStatus.HEALTHY
                message = f"Memory usage normal: {used_percentage:.1f}%"
            
            return HealthCheck(
                name="memory",
                status=status,
                message=message,
                response_time=response_time,
                details={
                    "total_gb": round(memory.total / (1024**3), 2),
                    "used_gb": round(memory.used / (1024**3), 2),
                    "available_gb": round(memory.available / (1024**3), 2),
                    "used_percentage": round(used_percentage, 1)
                }
            )
        
        except ImportError:
            return HealthCheck(
                name="memory",
                status=HealthStatus.DEGRADED,
                message="psutil not available for memory monitoring",
                response_time=0.0
            )
        except Exception as e:
            return HealthCheck(
                name="memory",
                status=HealthStatus.DEGRADED,
                message=f"Memory check failed: {str(e)}",
                response_time=0.0
            )
    
    async def _check_dependencies(self) -> HealthCheck:
        """Check critical dependencies"""
        try:
            start_time = time.time()
            
            # Check critical imports
            critical_imports = [
                "fastapi",
                "pydantic",
                "openai",
                "supabase",
                "redis",
                "python-docx",
                "tiktoken"
            ]
            
            missing_imports = []
            for module in critical_imports:
                try:
                    __import__(module.replace("-", "_"))
                except ImportError:
                    missing_imports.append(module)
            
            response_time = time.time() - start_time
            
            if missing_imports:
                return HealthCheck(
                    name="dependencies",
                    status=HealthStatus.UNHEALTHY,
                    message=f"Missing critical dependencies: {', '.join(missing_imports)}",
                    response_time=response_time
                )
            else:
                return HealthCheck(
                    name="dependencies",
                    status=HealthStatus.HEALTHY,
                    message="All critical dependencies available",
                    response_time=response_time,
                    details={"checked_modules": len(critical_imports)}
                )
        
        except Exception as e:
            return HealthCheck(
                name="dependencies",
                status=HealthStatus.DEGRADED,
                message=f"Dependencies check failed: {str(e)}",
                response_time=0.0
            )

# Global health monitor instance
health_monitor = HealthMonitor()

# Health check endpoints
async def get_health_check(include_details: bool = False) -> Dict[str, Any]:
    """Get comprehensive health check results"""
    return await health_monitor.check_health(include_details=include_details)

async def get_readiness_check() -> Dict[str, Any]:
    """Get readiness check (critical services only)"""
    critical_checks = ["database", "openai"]
    
    results = {}
    overall_status = HealthStatus.HEALTHY
    
    for check_name in critical_checks:
        if check_name in health_monitor.checks:
            check_result = await health_monitor._run_check(
                check_name, 
                health_monitor.checks[check_name]
            )
            
            if check_result.status == HealthStatus.UNHEALTHY:
                overall_status = HealthStatus.UNHEALTHY
            elif check_result.status == HealthStatus.DEGRADED and overall_status == HealthStatus.HEALTHY:
                overall_status = HealthStatus.DEGRADED
            
            results[check_name] = {
                "status": check_result.status.value,
                "message": check_result.message,
                "response_time": check_result.response_time
            }
    
    return {
        "status": overall_status.value,
        "timestamp": time.time(),
        "checks": results
    }

async def get_liveness_check() -> Dict[str, Any]:
    """Get liveness check (basic application health)"""
    return {
        "status": "healthy",
        "timestamp": time.time(),
        "message": "Application is running",
        "version": settings.VERSION
    }