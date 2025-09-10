from fastapi import APIRouter, HTTPException, Depends, Request
from typing import Dict, Any
import logging
import uuid
from datetime import datetime
from app.models.schemas import QueryRequest, QueryResponse, QueryWithDocumentsRequest
from app.services.agent_service import AgentService, get_agent_service
from app.auth.models import User, Permission
from app.auth.security import get_current_active_user, require_permissions
from app.services.audit_service import get_audit_service
from app.core.secure_error_handler import secure_error_handler, secure_log_error, sanitize_for_logging

router = APIRouter()
logger = logging.getLogger(__name__)

@router.post("", response_model=QueryResponse)
async def process_query(
    query_request: QueryRequest,
    request: Request,
    agent_service: AgentService = Depends(get_agent_service)
):
    """
    Procesa una consulta normativa y devuelve la respuesta del agente especializado.
    """
    try:
        # SECURITY FIX: Sanitize query for logging
        sanitized_query = sanitize_for_logging(query_request.query[:100])
        logger.info(f"Procesando consulta: {sanitized_query}...")
        
        # Generar un ID único para la consulta
        query_id = uuid.uuid4()
        
        # Procesar la consulta con el sistema multi-agente
        response, metadata = await agent_service.process_query(query_request.query)
        
        # Construir y devolver la respuesta
        query_response = QueryResponse(
            response=response,
            query=query_request.query,
            query_id=query_id,
            timestamp=datetime.now(),
            metadata=metadata or {}
        )
        
        return query_response
    
    except Exception as e:
        # SECURITY FIX: Use secure error handler
        request_id = secure_error_handler.log_error_securely(
            e, 
            request, 
            context={"query_length": len(query_request.query), "endpoint": "process_query"}
        )
        
        error_response, status_code = secure_error_handler.create_error_response(
            e, 
            request_id=request_id,
            status_code=500
        )
        
        raise HTTPException(
            status_code=status_code,
            detail=error_response["message"]
        )

@router.post("/with-documents", response_model=QueryResponse)
async def process_query_with_documents(
    query_request: QueryWithDocumentsRequest,
    request: Request,
    agent_service: AgentService = Depends(get_agent_service)
):
    """
    Procesa una consulta normativa con documentos adjuntos para análisis GAP.
    """
    try:
        # SECURITY FIX: Sanitize query for logging
        sanitized_query = sanitize_for_logging(query_request.query[:100])
        logger.info(f"Procesando consulta con documentos: {sanitized_query}...")
        
        # Generar un ID único para la consulta
        query_id = uuid.uuid4()
        
        # Procesar documentos si están presentes
        processed_documents = []
        if query_request.documents:
            for doc in query_request.documents:
                try:
                    # Decodificar el contenido base64
                    import base64
                    decoded_content = base64.b64decode(doc.content).decode('utf-8', errors='ignore')
                    
                    processed_documents.append({
                        "name": doc.name,
                        "type": doc.type,
                        "content": decoded_content,
                        "size": doc.size
                    })
                    
                    # SECURITY FIX: Sanitize document name for logging
                    sanitized_doc_name = sanitize_for_logging(doc.name)
                    logger.info(f"Documento procesado: {sanitized_doc_name} ({doc.size} bytes)")
                    
                except Exception as e:
                    # SECURITY FIX: Sanitize error message and document name
                    sanitized_doc_name = sanitize_for_logging(doc.name)
                    secure_log_error(
                        f"Error procesando documento {sanitized_doc_name}", 
                        {"error": str(e), "doc_size": doc.size}
                    )
                    # Continuar con otros documentos
                    continue
        
        # Enriquecer la consulta con el contenido de los documentos
        enriched_query = query_request.query
        if processed_documents:
            # Agregar el contenido del primer documento a la consulta
            doc = processed_documents[0]
            enriched_query = f"""Realiza un análisis GAP del siguiente documento de política interna.

DOCUMENTO ANALIZAR: {doc['name']}

CONTENIDO DEL DOCUMENTO:
{doc['content'][:20000]}  # Limitamos a 20k caracteres para evitar problemas con tokens

CONSULTA ESPECÍFICA: {query_request.query}

Por favor, utiliza la herramienta perform_gap_analysis para comparar este documento con la normativa aplicable."""
        
        # Procesar la consulta con el sistema multi-agente
        response, metadata = await agent_service.process_query(enriched_query)
        
        # Añadir información sobre documentos procesados a los metadatos
        if processed_documents:
            # SECURITY FIX: Sanitize document metadata
            sanitized_docs = []
            for doc in processed_documents:
                sanitized_docs.append({
                    "name": sanitize_for_logging(doc["name"]), 
                    "size": doc["size"]
                })
            metadata["processed_documents"] = sanitized_docs
        
        # Construir y devolver la respuesta
        query_response = QueryResponse(
            response=response,
            query=query_request.query,  # Devolver la consulta original, no la enriquecida
            query_id=query_id,
            timestamp=datetime.now(),
            metadata=metadata or {}
        )
        
        return query_response
    
    except Exception as e:
        # SECURITY FIX: Use secure error handler
        request_id = secure_error_handler.log_error_securely(
            e, 
            request, 
            context={
                "query_length": len(query_request.query), 
                "document_count": len(query_request.documents) if query_request.documents else 0,
                "endpoint": "process_query_with_documents"
            }
        )
        
        error_response, status_code = secure_error_handler.create_error_response(
            e, 
            request_id=request_id,
            status_code=500
        )
        
        raise HTTPException(
            status_code=status_code,
            detail=error_response["message"]
        )