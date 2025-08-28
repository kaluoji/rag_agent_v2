from fastapi import APIRouter
from app.api.query import router as query_router
from app.api.report import router as report_router
from app.api.health import router as health_router
from app.api.webhook_endpoints import router as webhook_router
from app.auth.routes import router as auth_router

# Crear el router principal de la API
api_router = APIRouter()

# Incluir los routers de los diferentes módulos
api_router.include_router(health_router, tags=["health"])
api_router.include_router(auth_router, prefix="/auth", tags=["authentication"])
api_router.include_router(query_router, prefix="/query", tags=["query"])
api_router.include_router(report_router, prefix="/report", tags=["report"])
api_router.include_router(webhook_router, tags=["webhooks"])