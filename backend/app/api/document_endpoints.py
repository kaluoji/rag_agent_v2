# app/api/document_endpoints.py
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form, Request
from typing import List, Optional
from datetime import datetime
import uuid
from app.services.enhanced_agent_service import EnhancedAgentService
from app.models.schemas import QueryResponse, DocumentUploadResponse
from app.core.secure_error_handler import secure_error_handler, secure_log_error, sanitize_for_logging

router = APIRouter()

@router.post("/documents/upload", response_model=DocumentUploadResponse)
async def upload_documents(
    files: List[UploadFile] = File(...),
    request: Request,
    user_id: Optional[str] = Form(None),
    processing_options: Optional[str] = Form(None)
):
    """
    Endpoint dedicado para subir documentos.
    Devuelve IDs de documentos que pueden usarse en análisis posteriores.
    """
    # SECURITY FIX: Import DocumentService here to avoid potential issues
    from app.services.document_service import DocumentService
    document_service = DocumentService()
    
    try:
        # SECURITY FIX: Sanitize user_id for logging if provided
        sanitized_user_id = sanitize_for_logging(user_id) if user_id else None
        
        # Procesar opciones si se proporcionan
        options = {}
        if processing_options:
            import json
            try:
                options = json.loads(processing_options)
                # SECURITY FIX: Sanitize options for logging
                options = sanitize_for_logging(options) if isinstance(options, dict) else options
            except json.JSONDecodeError as e:
                secure_log_error("Invalid JSON in processing_options", {"error": str(e)})
                raise HTTPException(status_code=400, detail="Invalid processing options format")
        
        # SECURITY FIX: Log file upload attempt securely
        file_info = [{"filename": sanitize_for_logging(f.filename), "size": f.size} for f in files]
        secure_log_error(
            "Document upload initiated", 
            {"user_id": sanitized_user_id, "file_count": len(files), "files": file_info}
        )
        
        # Subir y procesar documentos
        document_metadata_list = await document_service.upload_and_process_documents(
            files=files,
            user_id=user_id,
            processing_options=options
        )
        
        return DocumentUploadResponse(
            document_ids=[doc.document_id for doc in document_metadata_list],
            documents_processed=len(document_metadata_list),
            upload_timestamp=datetime.now(),
            message="Documentos subidos y procesados exitosamente"
        )
        
    except HTTPException:
        raise  # Re-raise HTTP exceptions as-is
    except Exception as e:
        # SECURITY FIX: Use secure error handler
        request_id = secure_error_handler.log_error_securely(
            e, 
            request, 
            context={
                "file_count": len(files),
                "user_id_provided": bool(user_id),
                "endpoint": "upload_documents"
            }
        )
        
        error_response, status_code = secure_error_handler.create_error_response(
            e, 
            request_id=request_id,
            status_code=400
        )
        
        raise HTTPException(
            status_code=status_code,
            detail=error_response["message"]
        )

@router.post("/analysis/documents", response_model=QueryResponse)
async def analyze_documents(
    query: str = Form(...),
    document_ids: List[str] = Form(...),
    analysis_type: str = Form("comprehensive"),
    request: Request,
    # SECURITY FIX: Import function here to avoid potential issues
    # agent_service: EnhancedAgentService = Depends(get_enhanced_agent_service)
):
    """
    Analiza documentos previamente subidos usando tu sistema multi-agente.
    Este endpoint mantiene la separación entre subida y análisis.
    """
    try:
        # SECURITY FIX: Import service here to handle potential import issues
        from app.services.enhanced_agent_service import get_enhanced_agent_service
        agent_service = get_enhanced_agent_service()
        
        # SECURITY FIX: Sanitize input data for logging
        sanitized_query = sanitize_for_logging(query[:100])
        sanitized_doc_ids = [sanitize_for_logging(doc_id) for doc_id in document_ids]
        sanitized_analysis_type = sanitize_for_logging(analysis_type)
        
        secure_log_error(
            "Document analysis initiated", 
            {
                "query_preview": sanitized_query,
                "document_count": len(document_ids),
                "document_ids": sanitized_doc_ids,
                "analysis_type": sanitized_analysis_type
            }
        )
        
        # Usar el servicio mejorado que integra con tu arquitectura existente
        response, metadata = await agent_service.process_query_with_documents(
            query=query,
            document_ids=document_ids,
            analysis_type=analysis_type
        )
        
        return QueryResponse(
            response=response,
            query=query,
            query_id=uuid.uuid4(),
            timestamp=datetime.now(),
            metadata=metadata
        )
        
    except Exception as e:
        # SECURITY FIX: Use secure error handler
        request_id = secure_error_handler.log_error_securely(
            e, 
            request, 
            context={
                "query_length": len(query),
                "document_count": len(document_ids),
                "analysis_type": analysis_type,
                "endpoint": "analyze_documents"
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