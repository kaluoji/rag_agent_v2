from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
import logging
from sqlalchemy.orm import Session
from sqlalchemy import desc, and_, or_

from app.auth.models import AuditLog, AuditLogResponse
from app.core.config import settings

logger = logging.getLogger(__name__)

class AuditService:
    """Servicio de auditoría para logging de actividades del sistema."""
    
    def __init__(self, db_session: Session = None):
        self.db = db_session
        self.enabled = settings.ENABLE_AUDIT_LOGGING
    
    async def log_action(
        self,
        user_id: Optional[int],
        action: str,
        resource: str,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        endpoint: Optional[str] = None,
        method: Optional[str] = None,
        success: bool = True,
        error_message: Optional[str] = None
    ) -> Optional[AuditLog]:
        """
        Registrar una acción de auditoría.
        
        Args:
            user_id: ID del usuario que realizó la acción
            action: Tipo de acción realizada
            resource: Recurso afectado
            details: Detalles adicionales de la acción
            ip_address: IP desde donde se realizó la acción
            user_agent: User agent del cliente
            endpoint: Endpoint accedido
            method: Método HTTP utilizado
            success: Si la acción fue exitosa
            error_message: Mensaje de error si aplica
            
        Returns:
            Registro de auditoría creado
        """
        if not self.enabled:
            return None
        
        try:
            audit_log = AuditLog(
                user_id=user_id,
                action=action,
                resource=resource,
                details=details,
                ip_address=ip_address,
                user_agent=user_agent,
                endpoint=endpoint,
                method=method,
                success=success,
                error_message=error_message,
                timestamp=datetime.utcnow()
            )
            
            # Si tenemos sesión de DB, guardar inmediatamente
            if self.db:
                self.db.add(audit_log)
                self.db.commit()
                self.db.refresh(audit_log)
            
            # Log también en archivo
            log_level = logging.INFO if success else logging.WARNING
            logger.log(
                log_level,
                f"AUDIT: {action} on {resource} by user {user_id} from {ip_address} - {'SUCCESS' if success else 'FAILED'}"
            )
            
            return audit_log
            
        except Exception as e:
            logger.error(f"Error logging audit action: {e}")
            return None
    
    async def get_audit_logs(
        self,
        user_id: Optional[int] = None,
        action: Optional[str] = None,
        resource: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        success: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[AuditLogResponse]:
        """
        Obtener logs de auditoría con filtros.
        
        Args:
            user_id: Filtrar por usuario
            action: Filtrar por acción
            resource: Filtrar por recurso
            start_date: Fecha de inicio
            end_date: Fecha de fin
            success: Filtrar por éxito/fallo
            limit: Límite de resultados
            offset: Offset para paginación
            
        Returns:
            Lista de logs de auditoría
        """
        if not self.db:
            return []
        
        try:
            query = self.db.query(AuditLog)
            
            # Aplicar filtros
            if user_id:
                query = query.filter(AuditLog.user_id == user_id)
            
            if action:
                query = query.filter(AuditLog.action.ilike(f"%{action}%"))
            
            if resource:
                query = query.filter(AuditLog.resource.ilike(f"%{resource}%"))
            
            if start_date:
                query = query.filter(AuditLog.timestamp >= start_date)
            
            if end_date:
                query = query.filter(AuditLog.timestamp <= end_date)
            
            if success is not None:
                query = query.filter(AuditLog.success == success)
            
            # Ordenar por timestamp descendente
            query = query.order_by(desc(AuditLog.timestamp))
            
            # Aplicar límite y offset
            audit_logs = query.offset(offset).limit(limit).all()
            
            return [AuditLogResponse.from_orm(log) for log in audit_logs]
            
        except Exception as e:
            logger.error(f"Error retrieving audit logs: {e}")
            return []
    
    async def get_security_events(
        self,
        hours: int = 24,
        include_failed_only: bool = True
    ) -> List[AuditLogResponse]:
        """
        Obtener eventos de seguridad recientes.
        
        Args:
            hours: Horas hacia atrás a consultar
            include_failed_only: Solo incluir eventos fallidos
            
        Returns:
            Lista de eventos de seguridad
        """
        if not self.db:
            return []
        
        try:
            since = datetime.utcnow() - timedelta(hours=hours)
            
            # Acciones consideradas eventos de seguridad
            security_actions = [
                "login", "logout", "failed_login", "password_reset",
                "mfa_setup", "mfa_verify", "session_revoked",
                "permission_denied", "unauthorized_access"
            ]
            
            query = self.db.query(AuditLog).filter(
                and_(
                    AuditLog.timestamp >= since,
                    or_(*[AuditLog.action.ilike(f"%{action}%") for action in security_actions])
                )
            )
            
            if include_failed_only:
                query = query.filter(AuditLog.success == False)
            
            events = query.order_by(desc(AuditLog.timestamp)).limit(50).all()
            
            return [AuditLogResponse.from_orm(event) for event in events]
            
        except Exception as e:
            logger.error(f"Error retrieving security events: {e}")
            return []
    
    async def get_user_activity_summary(
        self,
        user_id: int,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Obtener resumen de actividad de un usuario.
        
        Args:
            user_id: ID del usuario
            days: Días hacia atrás a analizar
            
        Returns:
            Resumen de actividad
        """
        if not self.db:
            return {}
        
        try:
            since = datetime.utcnow() - timedelta(days=days)
            
            # Total de acciones
            total_actions = self.db.query(AuditLog).filter(
                and_(
                    AuditLog.user_id == user_id,
                    AuditLog.timestamp >= since
                )
            ).count()
            
            # Acciones exitosas vs fallidas
            successful_actions = self.db.query(AuditLog).filter(
                and_(
                    AuditLog.user_id == user_id,
                    AuditLog.timestamp >= since,
                    AuditLog.success == True
                )
            ).count()
            
            failed_actions = total_actions - successful_actions
            
            # Acciones más comunes
            common_actions = self.db.query(
                AuditLog.action,
                self.db.func.count(AuditLog.action).label('count')
            ).filter(
                and_(
                    AuditLog.user_id == user_id,
                    AuditLog.timestamp >= since
                )
            ).group_by(AuditLog.action).order_by(
                desc('count')
            ).limit(5).all()
            
            # IPs utilizadas
            unique_ips = self.db.query(AuditLog.ip_address).filter(
                and_(
                    AuditLog.user_id == user_id,
                    AuditLog.timestamp >= since,
                    AuditLog.ip_address.isnot(None)
                )
            ).distinct().count()
            
            # Última actividad
            last_activity = self.db.query(AuditLog).filter(
                AuditLog.user_id == user_id
            ).order_by(desc(AuditLog.timestamp)).first()
            
            return {
                "total_actions": total_actions,
                "successful_actions": successful_actions,
                "failed_actions": failed_actions,
                "success_rate": round((successful_actions / total_actions * 100) if total_actions > 0 else 0, 2),
                "common_actions": [{"action": action, "count": count} for action, count in common_actions],
                "unique_ips": unique_ips,
                "last_activity": last_activity.timestamp if last_activity else None,
                "period_days": days
            }
            
        except Exception as e:
            logger.error(f"Error getting user activity summary: {e}")
            return {}
    
    async def detect_suspicious_activity(
        self,
        hours: int = 24
    ) -> List[Dict[str, Any]]:
        """
        Detectar actividad sospechosa.
        
        Args:
            hours: Horas hacia atrás a analizar
            
        Returns:
            Lista de actividades sospechosas detectadas
        """
        if not self.db:
            return []
        
        try:
            since = datetime.utcnow() - timedelta(hours=hours)
            suspicious_activities = []
            
            # 1. Múltiples intentos de login fallidos
            failed_logins = self.db.query(
                AuditLog.ip_address,
                self.db.func.count(AuditLog.id).label('attempts')
            ).filter(
                and_(
                    AuditLog.action.ilike('%login%'),
                    AuditLog.success == False,
                    AuditLog.timestamp >= since,
                    AuditLog.ip_address.isnot(None)
                )
            ).group_by(AuditLog.ip_address).having(
                self.db.func.count(AuditLog.id) >= 5
            ).all()
            
            for ip, attempts in failed_logins:
                suspicious_activities.append({
                    "type": "multiple_failed_logins",
                    "ip_address": ip,
                    "attempts": attempts,
                    "severity": "high" if attempts >= 10 else "medium"
                })
            
            # 2. Accesos desde múltiples IPs para el mismo usuario
            user_ips = self.db.query(
                AuditLog.user_id,
                self.db.func.count(self.db.distinct(AuditLog.ip_address)).label('ip_count')
            ).filter(
                and_(
                    AuditLog.timestamp >= since,
                    AuditLog.user_id.isnot(None),
                    AuditLog.ip_address.isnot(None),
                    AuditLog.success == True
                )
            ).group_by(AuditLog.user_id).having(
                self.db.func.count(self.db.distinct(AuditLog.ip_address)) >= 3
            ).all()
            
            for user_id, ip_count in user_ips:
                suspicious_activities.append({
                    "type": "multiple_ips_same_user",
                    "user_id": user_id,
                    "ip_count": ip_count,
                    "severity": "medium"
                })
            
            # 3. Acceso fuera de horario laboral (ejemplo: fines de semana)
            weekend_access = self.db.query(AuditLog).filter(
                and_(
                    AuditLog.timestamp >= since,
                    AuditLog.success == True,
                    self.db.extract('dow', AuditLog.timestamp).in_([0, 6])  # Domingo = 0, Sábado = 6
                )
            ).count()
            
            if weekend_access > 0:
                suspicious_activities.append({
                    "type": "weekend_access",
                    "access_count": weekend_access,
                    "severity": "low"
                })
            
            return suspicious_activities
            
        except Exception as e:
            logger.error(f"Error detecting suspicious activity: {e}")
            return []
    
    async def log_webhook_received(
        self,
        source: str,
        event: str,
        webhook_id: Optional[str] = None,
        user_id: Optional[int] = None,
        ip_address: Optional[str] = None
    ) -> Optional[AuditLog]:
        """
        Log webhook reception for audit trail
        
        Args:
            source: Webhook source
            event: Event type
            webhook_id: Unique webhook ID
            user_id: User processing webhook
            ip_address: Source IP
            
        Returns:
            Audit log entry
        """
        return await self.log_action(
            user_id=user_id,
            action="webhook_received",
            resource=f"webhook/{source}",
            details={
                "source": source,
                "event": event,
                "webhook_id": webhook_id
            },
            ip_address=ip_address,
            success=True
        )
    
    async def log_webhook_error(
        self,
        source: str,
        event: str,
        error: str,
        user_id: Optional[int] = None,
        ip_address: Optional[str] = None
    ) -> Optional[AuditLog]:
        """
        Log webhook processing error
        
        Args:
            source: Webhook source
            event: Event type
            error: Error message
            user_id: User processing webhook
            ip_address: Source IP
            
        Returns:
            Audit log entry
        """
        return await self.log_action(
            user_id=user_id,
            action="webhook_error",
            resource=f"webhook/{source}",
            details={
                "source": source,
                "event": event,
                "error": error[:500]  # Truncate long errors
            },
            ip_address=ip_address,
            success=False,
            error_message=error
        )
    
    async def get_recent_webhook_stats(self, hours: int = 24) -> Dict[str, Any]:
        """
        Get recent webhook statistics
        
        Args:
            hours: Hours to look back
            
        Returns:
            Webhook statistics
        """
        if not self.db:
            return {"total": 0, "successful": 0, "failed": 0}
        
        try:
            since = datetime.utcnow() - timedelta(hours=hours)
            
            # Total webhooks
            total_webhooks = self.db.query(AuditLog).filter(
                and_(
                    AuditLog.action.in_(["webhook_received", "webhook_error"]),
                    AuditLog.timestamp >= since
                )
            ).count()
            
            # Successful webhooks
            successful_webhooks = self.db.query(AuditLog).filter(
                and_(
                    AuditLog.action == "webhook_received",
                    AuditLog.timestamp >= since,
                    AuditLog.success == True
                )
            ).count()
            
            # Failed webhooks
            failed_webhooks = self.db.query(AuditLog).filter(
                and_(
                    AuditLog.action == "webhook_error",
                    AuditLog.timestamp >= since
                )
            ).count()
            
            # Webhooks by source
            webhooks_by_source = self.db.query(
                AuditLog.resource,
                self.db.func.count(AuditLog.id).label('count')
            ).filter(
                and_(
                    AuditLog.action.in_(["webhook_received", "webhook_error"]),
                    AuditLog.timestamp >= since
                )
            ).group_by(AuditLog.resource).all()
            
            return {
                "total": total_webhooks,
                "successful": successful_webhooks,
                "failed": failed_webhooks,
                "success_rate": round((successful_webhooks / total_webhooks * 100) if total_webhooks > 0 else 0, 2),
                "by_source": [{"source": resource, "count": count} for resource, count in webhooks_by_source],
                "period_hours": hours
            }
            
        except Exception as e:
            logger.error(f"Error getting webhook statistics: {e}")
            return {"total": 0, "successful": 0, "failed": 0, "error": str(e)}

# Función factory para obtener servicio de auditoría
def get_audit_service(db_session: Session = None) -> AuditService:
    """
    Obtener instancia del servicio de auditoría.
    
    Args:
        db_session: Sesión de base de datos (opcional)
        
    Returns:
        Instancia del servicio de auditoría
    """
    return AuditService(db_session)