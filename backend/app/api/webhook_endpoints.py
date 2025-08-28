"""
Secure webhook validation endpoints for external integrations.
Follows the same patterns as other API endpoints with JWT validation and role-based access.
"""

import hashlib
import hmac
import json
import logging
import time
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta

from fastapi import APIRouter, Request, Response, HTTPException, Depends, status, Header
from pydantic import BaseModel, Field, validator
import redis

from app.auth.security import get_current_active_user, require_permissions
from app.auth.models import User, Permission
from app.core.config import settings
from app.core.secrets_manager import get_secret
from app.services.audit_service import get_audit_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhook", tags=["webhooks"])


class WebhookPayload(BaseModel):
    """Base webhook payload model"""
    event: str = Field(..., description="Event type")
    timestamp: Optional[int] = Field(default=None, description="Event timestamp")
    data: Dict[str, Any] = Field(default_factory=dict, description="Event data")
    source: str = Field(..., description="Webhook source")
    id: Optional[str] = Field(default=None, description="Unique event ID")

    @validator('timestamp', pre=True, always=True)
    def set_timestamp(cls, v):
        return v or int(time.time())


class WebhookResponse(BaseModel):
    """Webhook processing response"""
    status: str = Field(..., description="Processing status")
    message: str = Field(..., description="Response message")
    processed_at: datetime = Field(default_factory=datetime.utcnow)
    webhook_id: Optional[str] = Field(default=None)


class WebhookValidator:
    """Secure webhook validation with HMAC signatures and replay protection"""
    
    def __init__(self):
        self.redis_client = self._init_redis()
        self.replay_window = 300  # 5 minutes
        
    def _init_redis(self) -> Optional[redis.Redis]:
        """Initialize Redis for replay protection"""
        try:
            if settings.REDIS_URL:
                client = redis.from_url(
                    settings.REDIS_URL,
                    password=settings.REDIS_PASSWORD,
                    db=settings.REDIS_DB,
                    decode_responses=True
                )
                client.ping()
                return client
        except Exception as e:
            logger.warning(f"Redis not available for webhook replay protection: {e}")
        return None
    
    def validate_signature(
        self, 
        payload: bytes, 
        signature: str, 
        source: str
    ) -> bool:
        """
        Validate HMAC signature for webhook payload
        
        Args:
            payload: Raw request body
            signature: Provided signature (e.g., 'sha256=...')
            source: Webhook source to determine secret
            
        Returns:
            True if signature is valid
        """
        try:
            # Get webhook secret for source
            webhook_secret = self._get_webhook_secret(source)
            if not webhook_secret:
                logger.error(f"No webhook secret configured for source: {source}")
                return False
            
            # Parse signature
            if not signature.startswith('sha256='):
                logger.warning(f"Invalid signature format from {source}")
                return False
            
            expected_signature = signature[7:]  # Remove 'sha256=' prefix
            
            # Calculate HMAC
            calculated_signature = hmac.new(
                webhook_secret.encode('utf-8'),
                payload,
                hashlib.sha256
            ).hexdigest()
            
            # Secure comparison
            is_valid = hmac.compare_digest(expected_signature, calculated_signature)
            
            if not is_valid:
                logger.warning(f"Invalid webhook signature from {source}")
            
            return is_valid
            
        except Exception as e:
            logger.error(f"Error validating webhook signature: {e}")
            return False
    
    def check_replay_protection(self, webhook_id: str, timestamp: int) -> bool:
        """
        Check for replay attacks using timestamp and unique ID
        
        Args:
            webhook_id: Unique webhook/event ID
            timestamp: Webhook timestamp
            
        Returns:
            True if webhook is valid (not a replay)
        """
        try:
            current_time = int(time.time())
            
            # Check timestamp window
            if abs(current_time - timestamp) > self.replay_window:
                logger.warning(f"Webhook timestamp outside allowed window: {timestamp}")
                return False
            
            # Check for duplicate webhook ID
            if self.redis_client and webhook_id:
                key = f"webhook_id:{webhook_id}"
                
                # Check if we've seen this ID before
                if self.redis_client.exists(key):
                    logger.warning(f"Duplicate webhook ID detected: {webhook_id}")
                    return False
                
                # Store the ID with expiration
                self.redis_client.setex(
                    key, 
                    self.replay_window * 2,  # Keep longer than window
                    current_time
                )
            
            return True
            
        except Exception as e:
            logger.error(f"Error checking webhook replay protection: {e}")
            return True  # Fail open to avoid blocking legitimate webhooks
    
    def _get_webhook_secret(self, source: str) -> Optional[str]:
        """Get webhook secret for source"""
        secret_key = f"webhook_secret_{source.lower()}"
        
        # Try secrets manager first
        secret = get_secret(secret_key)
        if secret:
            return secret
        
        # Fallback to environment variable
        env_key = f"WEBHOOK_SECRET_{source.upper()}"
        return get_secret(secret_key, env_key)


# Initialize validator
webhook_validator = WebhookValidator()


async def validate_webhook_signature(
    request: Request,
    x_signature: Optional[str] = Header(None, alias="x-signature"),
    x_hub_signature: Optional[str] = Header(None, alias="x-hub-signature"),
    x_hub_signature_256: Optional[str] = Header(None, alias="x-hub-signature-256")
):
    """Dependency to validate webhook signatures"""
    
    # Get raw body
    body = await request.body()
    
    # Try different signature header formats
    signature = x_hub_signature_256 or x_hub_signature or x_signature
    
    if not signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing webhook signature"
        )
    
    # Extract source from URL path or headers
    source = request.path_params.get('source', 'default')
    
    # Validate signature
    if not webhook_validator.validate_signature(body, signature, source):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature"
        )
    
    return True


@router.post("/receive/{source}")
async def receive_webhook(
    source: str,
    request: Request,
    payload: WebhookPayload,
    signature_valid: bool = Depends(validate_webhook_signature),
    current_user: User = Depends(require_permissions(Permission.WEBHOOK_MANAGE))
) -> WebhookResponse:
    """
    Secure webhook receiver with signature validation and replay protection
    
    Args:
        source: Webhook source identifier
        payload: Webhook payload
        signature_valid: Signature validation result
        current_user: Authenticated user (required for webhook processing)
    
    Returns:
        Webhook processing response
    """
    
    try:
        # Additional replay protection check
        if payload.id and payload.timestamp:
            if not webhook_validator.check_replay_protection(payload.id, payload.timestamp):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Duplicate or replayed webhook detected"
                )
        
        # Log webhook reception
        audit_service = get_audit_service()
        await audit_service.log_webhook_received(
            source=source,
            event=payload.event,
            webhook_id=payload.id,
            user_id=current_user.id
        )
        
        # Process webhook based on source and event
        processing_result = await process_webhook_event(source, payload, current_user)
        
        logger.info(f"Webhook processed successfully: {source}/{payload.event}")
        
        return WebhookResponse(
            status="success",
            message=f"Webhook {payload.event} from {source} processed successfully",
            webhook_id=payload.id
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing webhook from {source}: {e}")
        
        # Log error
        audit_service = get_audit_service()
        await audit_service.log_webhook_error(
            source=source,
            event=payload.event,
            error=str(e),
            user_id=current_user.id
        )
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error processing webhook"
        )


@router.get("/status")
async def webhook_status(
    current_user: User = Depends(require_permissions(Permission.WEBHOOK_VIEW))
) -> Dict[str, Any]:
    """
    Get webhook system status
    
    Returns:
        System status and statistics
    """
    
    try:
        # Get Redis status
        redis_status = "healthy" if webhook_validator.redis_client else "unavailable"
        if webhook_validator.redis_client:
            try:
                webhook_validator.redis_client.ping()
            except:
                redis_status = "unhealthy"
        
        # Get recent webhook statistics (if audit service has them)
        audit_service = get_audit_service()
        recent_webhooks = await audit_service.get_recent_webhook_stats()
        
        return {
            "status": "healthy",
            "redis_replay_protection": redis_status,
            "replay_window_seconds": webhook_validator.replay_window,
            "recent_webhooks": recent_webhooks,
            "timestamp": datetime.utcnow()
        }
        
    except Exception as e:
        logger.error(f"Error getting webhook status: {e}")
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.utcnow()
        }


@router.get("/sources")
async def list_webhook_sources(
    current_user: User = Depends(require_permissions(Permission.WEBHOOK_VIEW))
) -> Dict[str, Any]:
    """
    List configured webhook sources
    
    Returns:
        Available webhook sources and their configuration status
    """
    
    # Common webhook sources that might be configured
    possible_sources = [
        'github', 'gitlab', 'stripe', 'paypal', 'slack', 
        'discord', 'zapier', 'custom', 'openai', 'supabase'
    ]
    
    sources = {}
    for source in possible_sources:
        secret = webhook_validator._get_webhook_secret(source)
        sources[source] = {
            'configured': secret is not None,
            'secret_length': len(secret) if secret else 0
        }
    
    return {
        "sources": sources,
        "total_configured": sum(1 for s in sources.values() if s['configured']),
        "timestamp": datetime.utcnow()
    }


async def process_webhook_event(
    source: str, 
    payload: WebhookPayload, 
    user: User
) -> Dict[str, Any]:
    """
    Process webhook event based on source and event type
    
    Args:
        source: Webhook source
        payload: Webhook payload
        user: User processing the webhook
        
    Returns:
        Processing result
    """
    
    # Route to appropriate processor based on source
    processors = {
        'github': process_github_webhook,
        'stripe': process_stripe_webhook,
        'openai': process_openai_webhook,
        'custom': process_custom_webhook
    }
    
    processor = processors.get(source, process_default_webhook)
    return await processor(payload, user)


async def process_github_webhook(payload: WebhookPayload, user: User) -> Dict[str, Any]:
    """Process GitHub webhook events"""
    
    if payload.event == 'push':
        # Handle code push events
        logger.info(f"Processing GitHub push event for user {user.username}")
        return {"processed": True, "action": "code_push_processed"}
    
    elif payload.event == 'pull_request':
        # Handle PR events
        logger.info(f"Processing GitHub PR event for user {user.username}")
        return {"processed": True, "action": "pr_processed"}
    
    return {"processed": True, "action": "github_event_logged"}


async def process_stripe_webhook(payload: WebhookPayload, user: User) -> Dict[str, Any]:
    """Process Stripe webhook events"""
    
    if payload.event == 'payment_intent.succeeded':
        logger.info(f"Processing Stripe payment success for user {user.username}")
        return {"processed": True, "action": "payment_processed"}
    
    return {"processed": True, "action": "stripe_event_logged"}


async def process_openai_webhook(payload: WebhookPayload, user: User) -> Dict[str, Any]:
    """Process OpenAI webhook events"""
    
    logger.info(f"Processing OpenAI event {payload.event} for user {user.username}")
    return {"processed": True, "action": "openai_event_processed"}


async def process_custom_webhook(payload: WebhookPayload, user: User) -> Dict[str, Any]:
    """Process custom webhook events"""
    
    logger.info(f"Processing custom event {payload.event} for user {user.username}")
    
    # Add your custom processing logic here
    # Example: trigger report generation, update database, send notifications
    
    return {"processed": True, "action": "custom_event_processed"}


async def process_default_webhook(payload: WebhookPayload, user: User) -> Dict[str, Any]:
    """Default webhook processor"""
    
    logger.info(f"Processing default webhook {payload.event} from {payload.source} for user {user.username}")
    return {"processed": True, "action": "default_processing"}