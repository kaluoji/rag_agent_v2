# app/api/document_endpoints.py
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from typing import List, Optional
from app.services.enhanced_agent_service import EnhancedAgentService
from app.models.schemas import QueryResponse, DocumentUploadResponse

router = APIRouter()

@router.post("/documents/upload", response_model=DocumentUploadResponse)
async def upload_documents(
    files: List[UploadFile] = File(...),
    user_id: Optional[str] = Form(None),
    processing_options: Optional[str] = Form(None)
):
    """
    Endpoint dedicado para subir documentos.
    Devuelve IDs de documentos que pueden usarse en análisis posteriores.
    """
    document_service = DocumentService()
    
    try:
        # Procesar opciones si se proporcionan
        options = {}
        if processing_options:
            import json
            options = json.loads(processing_options)
        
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
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/analysis/documents", response_model=QueryResponse)
async def analyze_documents(
    query: str = Form(...),
    document_ids: List[str] = Form(...),
    analysis_type: str = Form("comprehensive"),
    agent_service: EnhancedAgentService = Depends(get_enhanced_agent_service)
):
    """
    Analiza documentos previamente subidos usando tu sistema multi-agente.
    Este endpoint mantiene la separación entre subida y análisis.
    """
    try:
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
        raise HTTPException(status_code=500, detail=str(e))