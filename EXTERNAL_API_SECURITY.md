# Mejoras de Seguridad en Integraciones con APIs Externas

## Resumen de Implementación

Este documento detalla las mejoras de seguridad implementadas para las integraciones con APIs externas, manteniendo total compatibilidad con la arquitectura existente del proyecto RAG Agent.

## Componentes Implementados

### 1. **Gestor Seguro de Secretos** (`app/core/secrets_manager.py`)

**Integración**: Extiende el patrón de configuración existente en `app/core/config.py`

#### Características:
- **Cifrado**: Secretos cifrados con Fernet usando PBKDF2
- **Caché con TTL**: Cache local (5 min) + Redis distribuido
- **Rotación automática**: Funciones para rotar secretos sin downtime
- **Compatibilidad**: Mantiene acceso a `settings` existente como fallback

#### Uso:
```python
from app.core.secrets_manager import secure_settings, get_secret

# Reemplaza settings.openai_api_key con:
api_key = secure_settings.openai_api_key

# O directamente:
api_key = get_secret('openai_api_key', 'OPENAI_API_KEY')

# Rotar secreto:
rotate_secret('openai_api_key', 'nuevo_valor')
```

### 2. **Cliente HTTP Seguro** (`app/services/http_client_service.py`)

**Integración**: Nuevo servicio junto a otros en `app/services/`

#### Características:
- **TLS/SSL verificado**: Certificados validados obligatoriamente
- **Circuit Breaker**: Protección contra servicios caídos
- **Rate Limiting por host**: Límites configurables por servicio
- **Reintentos con backoff**: Usando `tenacity` ya instalado
- **Whitelist/Blacklist**: Control granular de hosts permitidos

#### Uso:
```python
from app.services.http_client_service import openai_client, get_secure_client

# Clientes preconfigurados:
response = await openai_client.post("https://api.openai.com/v1/chat/completions", json=data)

# Cliente genérico:
client = get_secure_client("mi_servicio")
client.configure_rate_limit("api.ejemplo.com", 60, 60)  # 60 req/min
response = await client.get("https://api.ejemplo.com/data")
```

### 3. **Rate Limiting Extendido** (Extensión de `app/core/security_middleware.py`)

**Integración**: Extiende middleware existente sin romper funcionalidad

#### Nuevos Middleware:
- **`ExternalAPIRateLimitMiddleware`**: Rate limiting específico por servicio externo
- **`ExternalAPIAuditMiddleware`**: Auditoría detallada de llamadas externas

#### Configuración:
```python
# Ya configurado en main.py
# Rate limits por servicio:
# - OpenAI: 60 req/min
# - Supabase: 100 req/min  
# - Webhooks: 30 req/min
# - Scraping: 20 req/min
```

### 4. **Validación de Webhooks** (`app/api/webhook_endpoints.py`)

**Integración**: Sigue el patrón de otros endpoints como `query.py` y `report.py`

#### Características:
- **Validación HMAC**: Firmas SHA-256 obligatorias
- **Protección contra replay**: TTL + Redis para IDs únicos
- **Autenticación JWT**: Requiere permisos `WEBHOOK_MANAGE`
- **Auditoría completa**: Logs de todos los webhooks recibidos

#### Uso:
```python
# Endpoint: POST /api/webhook/receive/{source}
# Headers requeridos:
# - Authorization: Bearer <jwt_token>
# - X-Hub-Signature-256: sha256=<hmac_signature>

# Configurar secreto del webhook:
from app.core.secrets_manager import set_secret
set_secret('webhook_secret_github', 'tu_secreto_webhook')
```

### 5. **Tests Integrales** (`backend/tests/test_external_api_security.py`)

**Integración**: Sigue el patrón de tests existente

#### Cobertura:
- Tests unitarios para todos los componentes
- Tests de integración con FastAPI
- Tests de seguridad y edge cases
- Mocking de dependencias externas (Redis, APIs)

## Configuración Requerida

### Variables de Entorno (.env)

```bash
# Secretos de webhooks (opcionales)
WEBHOOK_SECRET_GITHUB=tu_secreto_github
WEBHOOK_SECRET_STRIPE=tu_secreto_stripe
WEBHOOK_SECRET_CUSTOM=tu_secreto_custom

# Redis (ya configurado)
REDIS_URL=redis://localhost:6379
REDIS_PASSWORD=tu_password_redis
```

### Configuración de Producción

```python
# Los siguientes ajustes ya están validados en config.py:
# - HTTPS obligatorio en producción
# - Rate limits más estrictos
# - Logging de auditoría habilitado
# - Headers de seguridad aplicados
```

## Endpoints Nuevos

### Webhooks

| Endpoint | Método | Permisos | Descripción |
|----------|---------|----------|-------------|
| `/api/webhook/receive/{source}` | POST | `WEBHOOK_MANAGE` | Recibir webhook validado |
| `/api/webhook/status` | GET | `WEBHOOK_VIEW` | Estado del sistema |
| `/api/webhook/sources` | GET | `WEBHOOK_VIEW` | Fuentes configuradas |

## Compatibilidad y Migración

### **Sin cambios requeridos en código existente**

Los componentes están diseñados como **extensiones** de la funcionalidad actual:

1. **Configuración existente sigue funcionando**: `settings.openai_api_key` funciona igual
2. **Middleware se agrega sin romper**: Nuevos middleware son adicionales
3. **Servicios mantienen APIs**: Los servicios existentes no cambian
4. **Tests no requieren modificación**: Tests existentes siguen pasando

### **Migración Gradual Recomendada**

1. **Inmediata**: Los middleware ya están activos, proporcionan protección automática
2. **Fase 1**: Migrar a `secure_settings` para secretos sensibles
3. **Fase 2**: Usar `SecureHTTPClient` para nuevas integraciones
4. **Fase 3**: Configurar webhooks según necesidades

## Monitoreo y Debugging

### Logs de Auditoría

```python
# Ver logs de APIs externas:
GET /api/audit/logs?action=external_api_request

# Ver estadísticas de webhooks:
GET /api/webhook/status
```

### Health Checks

```python
from app.core.secrets_manager import get_secrets_health
from app.services.http_client_service import ExternalAPIClients

# Estado de secretos:
secrets_health = get_secrets_health()

# Estado de clientes HTTP:
clients_stats = ExternalAPIClients.get_all_stats()
```

### Rate Limit Status

```python
# En middleware, agregar headers informativos:
X-RateLimit-Remaining: 45
X-RateLimit-Reset: 1640995200
X-RateLimit-Limit: 100
```

## Ejemplos de Integración

### Modificar Agente Existente

```python
# Antes:
import httpx
response = await httpx.AsyncClient().get("https://api.externa.com/data")

# Después:
from app.services.http_client_service import get_secure_client
client = get_secure_client("mi_agente")
response = await client.get("https://api.externa.com/data")
```

### Secretos Seguros

```python
# Antes:
api_key = settings.openai_api_key

# Después:
from app.core.secrets_manager import secure_settings
api_key = secure_settings.openai_api_key  # Con cifrado y caché
```

### Webhook Handler

```python
@router.post("/webhook/mi-servicio")
async def mi_webhook(
    payload: WebhookPayload,
    signature_valid: bool = Depends(validate_webhook_signature),
    user: User = Depends(require_permissions(Permission.WEBHOOK_MANAGE))
):
    # Procesar webhook seguro
    return {"status": "processed"}
```

## Seguridad por Capas

La implementación proporciona **defensa en profundidad**:

1. **Capa de Red**: HTTPS obligatorio, validación TLS
2. **Capa de Aplicación**: Rate limiting, circuit breakers
3. **Capa de Autenticación**: JWT, permisos granulares
4. **Capa de Datos**: Cifrado de secretos, validación HMAC
5. **Capa de Auditoría**: Logging completo, detección de anomalías

## Rendimiento

- **Caché local**: Reduce latencia en acceso a secretos
- **Circuit breakers**: Evita cascadas de fallos
- **Rate limiting inteligente**: Protege sin bloquear uso legítimo
- **Async/await**: Mantiene el patrón no bloqueante existente

## Próximos Pasos

1. **Configurar secretos de webhooks** según integraciones necesarias
2. **Migrar componentes críticos** a clientes seguros gradualmente  
3. **Monitorear métricas** de rate limiting y circuit breakers
4. **Ajustar límites** basándose en patrones de uso reales

La implementación está lista para uso en producción y proporciona una base sólida para futuras integraciones seguras con APIs externas.