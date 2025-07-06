# app/services/document_service.py
from fastapi import UploadFile, HTTPException
from typing import List, Dict, Any, Optional
import uuid
import asyncio
import logging
from datetime import datetime, timedelta
import os
import json
from pathlib import Path

from app.core.config import settings
from app.models.schemas import DocumentMetadata, DocumentProcessingResult

logger = logging.getLogger(__name__)

class DocumentService:
    """
    Servicio dedicado a la gestión de documentos que se integra
    con tu arquitectura multi-agente existente.
    """
    
    def __init__(self):
        self.document_storage = os.path.join(settings.REPORTS_DIR, "uploaded_documents")
        os.makedirs(self.document_storage, exist_ok=True)
        
        self.metadata_storage = os.path.join(self.document_storage, "metadata")
        os.makedirs(self.metadata_storage, exist_ok=True)
    
    async def upload_and_process_documents(
        self, 
        files: List[UploadFile],
        user_id: Optional[str] = None,
        processing_options: Optional[Dict[str, Any]] = None
    ) -> List[DocumentMetadata]:
        """
        Sube y procesa documentos, devolviendo metadatos para uso posterior.
        Esto separa la subida del análisis, siguiendo mejores prácticas comerciales.
        """
        processed_documents = []
        
        for file in files:
            try:
                # Generar ID único para el documento
                document_id = str(uuid.uuid4())
                
                # Validaciones de seguridad (usa las mismas del código anterior)
                await self._validate_file_security(file)
                
                # Procesar y almacenar el documento
                document_metadata = await self._process_single_document(
                    file, document_id, user_id, processing_options
                )
                
                processed_documents.append(document_metadata)
                
            except Exception as e:
                logger.error(f"Error procesando documento {file.filename}: {e}")
                # En un entorno comercial, podrías querer continuar con otros archivos
                # o fallar completamente dependiendo de tus requisitos de negocio
                raise HTTPException(
                    status_code=400,
                    detail=f"Error procesando {file.filename}: {str(e)}"
                )
        
        return processed_documents
    
    async def _process_single_document(
        self,
        file: UploadFile,
        document_id: str,
        user_id: Optional[str],
        processing_options: Optional[Dict[str, Any]]
    ) -> DocumentMetadata:
        """Procesa un único documento y guarda sus metadatos."""
        
        # Leer contenido del archivo
        content = await file.read()
        
        # Guardar archivo original (temporal)
        file_path = os.path.join(self.document_storage, f"{document_id}_{file.filename}")
        with open(file_path, "wb") as f:
            f.write(content)
        
        # Extraer texto usando la lógica del DocumentProcessor anterior
        await file.seek(0)  # Resetear puntero
        extracted_text = await self._extract_text_from_file(file)
        
        # Crear metadatos del documento
        metadata = DocumentMetadata(
            document_id=document_id,
            original_filename=file.filename,
            content_type=file.content_type,
            file_size=len(content),
            extracted_text_length=len(extracted_text),
            upload_timestamp=datetime.now(),
            user_id=user_id,
            file_path=file_path,
            extracted_text=extracted_text,  # En producción, podrías almacenar esto por separado
            processing_status="completed",
            expires_at=datetime.now() + timedelta(hours=24)  # TTL de 24 horas
        )
        
        # Guardar metadatos
        await self._save_document_metadata(metadata)
        
        return metadata
    
    async def get_document_by_id(self, document_id: str) -> Optional[DocumentMetadata]:
        """Recupera metadatos de un documento por su ID."""
        metadata_path = os.path.join(self.metadata_storage, f"{document_id}.json")
        
        if not os.path.exists(metadata_path):
            return None
        
        try:
            with open(metadata_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # Verificar si el documento ha expirado
            expires_at = datetime.fromisoformat(data["expires_at"])
            if datetime.now() > expires_at:
                # Limpiar documento expirado
                await self._cleanup_expired_document(document_id)
                return None
            
            return DocumentMetadata(**data)
            
        except Exception as e:
            logger.error(f"Error cargando metadatos del documento {document_id}: {e}")
            return None
    
    async def _save_document_metadata(self, metadata: DocumentMetadata):
        """Guarda metadatos del documento en formato JSON."""
        metadata_path = os.path.join(self.metadata_storage, f"{metadata.document_id}.json")
        
        # Convertir a diccionario serializable
        metadata_dict = metadata.dict()
        metadata_dict["upload_timestamp"] = metadata_dict["upload_timestamp"].isoformat()
        metadata_dict["expires_at"] = metadata_dict["expires_at"].isoformat()
        
        with open(metadata_path, "w", encoding="utf-8") as f:
            json.dump(metadata_dict, f, ensure_ascii=False, indent=2)
