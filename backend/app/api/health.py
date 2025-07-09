"""
Health check endpoints for the RAG Agent API.
Provides comprehensive health monitoring and status endpoints.
"""

from fastapi import APIRouter, Query, HTTPException
from typing import Dict, Any
from app.core.health import get_health_check, get_readiness_check, get_liveness_check

router = APIRouter()

@router.get("/health", response_model=Dict[str, Any])
async def health_check(
    details: bool = Query(False, description="Include detailed health information")
) -> Dict[str, Any]:
    """
    Comprehensive health check endpoint.
    
    Returns overall system health including:
    - Database connectivity
    - External API status  
    - Resource usage
    - Dependencies
    
    Args:
        details: Include detailed information for each check
    """
    try:
        health_status = await get_health_check(include_details=details)
        
        # Set HTTP status code based on health
        if health_status["status"] == "unhealthy":
            raise HTTPException(status_code=503, detail=health_status)
        
        return health_status
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "status": "unhealthy",
                "message": f"Health check failed: {str(e)}",
                "timestamp": __import__("time").time()
            }
        )

@router.get("/ready", response_model=Dict[str, Any])
async def readiness_check() -> Dict[str, Any]:
    """
    Readiness check endpoint for Kubernetes.
    
    Checks if the application is ready to serve traffic.
    Only validates critical services required for operation.
    """
    try:
        readiness_status = await get_readiness_check()
        
        if readiness_status["status"] == "unhealthy":
            raise HTTPException(status_code=503, detail=readiness_status)
        
        return readiness_status
        
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "message": f"Readiness check failed: {str(e)}",
                "timestamp": __import__("time").time()
            }
        )

@router.get("/live", response_model=Dict[str, Any])
async def liveness_check() -> Dict[str, Any]:
    """
    Liveness check endpoint for Kubernetes.
    
    Simple check to verify the application is running.
    Should only fail if the application needs to be restarted.
    """
    try:
        return await get_liveness_check()
        
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "message": f"Liveness check failed: {str(e)}",
                "timestamp": __import__("time").time()
            }
        )

@router.get("/version", response_model=Dict[str, str])
async def version_info() -> Dict[str, str]:
    """
    Get application version information.
    """
    from app.core.config import settings
    
    return {
        "version": settings.VERSION,
        "name": settings.PROJECT_NAME,
        "description": settings.PROJECT_DESCRIPTION,
        "environment": settings.ENVIRONMENT
    }