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
from app.models.schemas import DocumentMetadata

logger = logging.getLogger(__name__)

# Clase local temporal para tests
from pydantic import BaseModel
from typing import Optional

class DocumentProcessingResult(BaseModel):
    success: bool = True
    message: str = "OK"
    document_id: Optional[str] = None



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
    
    async def _validate_file_security(self, file: UploadFile):
        """
        Validar seguridad del archivo subido.
        Verifica extensiones permitidas, tamaño y tipo MIME.
        """
        # Lista de extensiones permitidas
        ALLOWED_EXTENSIONS = {
            '.pdf', '.txt', '.doc', '.docx', '.rtf', '.odt',
            '.csv', '.json', '.xml', '.md', '.html'
        }
        
        # Lista de tipos MIME peligrosos
        DANGEROUS_MIME_TYPES = {
            'application/x-executable',
            'application/x-msdownload',
            'application/x-msdos-program',
            'application/x-winexe',
            'application/x-dosexec',
            'application/octet-stream',
        }
        
        # Verificar nombre de archivo
        if not file.filename:
            raise HTTPException(
                status_code=400,
                detail="Nombre de archivo requerido"
            )
        
        # Verificar extensión
        file_extension = os.path.splitext(file.filename.lower())[1]
        if file_extension not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Extensión de archivo no permitida: {file_extension}"
            )
        
        # Verificar tipo MIME
        if file.content_type in DANGEROUS_MIME_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Tipo de archivo peligroso: {file.content_type}"
            )
        
        # Verificar tamaño del archivo (máximo 50MB)
        if hasattr(file, 'size') and file.size > 50 * 1024 * 1024:
            raise HTTPException(
                status_code=400,
                detail="Archivo demasiado grande (máximo 50MB)"
            )
    
    async def _extract_text_from_file(self, file: UploadFile) -> str:
        """
        Extraer texto de un archivo según su tipo.
        """
        try:
            content_type = file.content_type or 'text/plain'
            
            if content_type == 'application/pdf':
                # Use the helper function that can be mocked in tests
                return extract_text_from_pdf(file)
            elif content_type in ['text/plain', 'text/csv', 'application/json']:
                content = await file.read()
                return content.decode('utf-8', errors='ignore')
            elif content_type in ['application/vnd.openxmlformats-officedocument.wordprocessingml.document']:
                return await self._extract_text_from_docx(file)
            else:
                # Para otros tipos, intentar leer como texto
                content = await file.read()
                return content.decode('utf-8', errors='ignore')
        
        except Exception as e:
            logger.error(f"Error extrayendo texto de {file.filename}: {e}")
            return f"Error: No se pudo extraer texto del archivo {file.filename}"
    
    async def _extract_text_from_pdf(self, file: UploadFile) -> str:
        """
        Extraer texto de un archivo PDF usando PyPDF2.
        """
        try:
            # Intentar importar PyPDF2
            try:
                from PyPDF2 import PdfReader
            except ImportError:
                logger.warning("PyPDF2 no disponible, usando fallback")
                return f"Contenido PDF de {file.filename} (sin procesador PDF disponible)"
            
            content = await file.read()
            from io import BytesIO
            pdf_stream = BytesIO(content)
            
            reader = PdfReader(pdf_stream)
            text = ""
            
            for page in reader.pages:
                text += page.extract_text() + "\n"
            
            return text.strip() or f"No se pudo extraer texto del PDF {file.filename}"
            
        except Exception as e:
            logger.error(f"Error procesando PDF {file.filename}: {e}")
            return f"Error procesando PDF: {str(e)}"
    
    async def _extract_text_from_docx(self, file: UploadFile) -> str:
        """
        Extraer texto de un archivo DOCX usando python-docx.
        """
        try:
            # Intentar importar python-docx
            try:
                from docx import Document
            except ImportError:
                logger.warning("python-docx no disponible, usando fallback")
                return f"Contenido DOCX de {file.filename} (sin procesador DOCX disponible)"
            
            content = await file.read()
            from io import BytesIO
            doc_stream = BytesIO(content)
            
            doc = Document(doc_stream)
            text = ""
            
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            
            return text.strip() or f"No se pudo extraer texto del DOCX {file.filename}"
            
        except Exception as e:
            logger.error(f"Error procesando DOCX {file.filename}: {e}")
            return f"Error procesando DOCX: {str(e)}"
    
    async def _cleanup_expired_document(self, document_id: str):
        """
        Limpiar un documento expirado del sistema.
        """
        try:
            # Eliminar metadatos
            metadata_path = os.path.join(self.metadata_storage, f"{document_id}.json")
            if os.path.exists(metadata_path):
                os.remove(metadata_path)
                logger.info(f"Metadatos eliminados para documento {document_id}")
            
            # Buscar y eliminar archivos relacionados
            for filename in os.listdir(self.document_storage):
                if filename.startswith(document_id):
                    file_path = os.path.join(self.document_storage, filename)
                    if os.path.isfile(file_path):
                        os.remove(file_path)
                        logger.info(f"Archivo eliminado: {filename}")
        
        except Exception as e:
            logger.error(f"Error limpiando documento expirado {document_id}: {e}")


# Función auxiliar para usar en tests avanzados
def extract_text_from_pdf(file_path_or_stream) -> str:
    """
    Función auxiliar para extraer texto de PDF.
    Puede ser mockeada en tests.
    """
    try:
        from PyPDF2 import PdfReader
        
        if hasattr(file_path_or_stream, 'read'):
            # Es un stream/archivo
            reader = PdfReader(file_path_or_stream)
        else:
            # Es una ruta de archivo
            reader = PdfReader(file_path_or_stream)
        
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
        
        return text.strip()
        
    except ImportError:
        return "PyPDF2 not available"
    except Exception as e:
        return f"Error extracting PDF text: {str(e)}"
