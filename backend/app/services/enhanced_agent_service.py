# app/services/enhanced_agent_service.py
from app.services.agent_service import AgentService as BaseAgentService
from app.services.document_service import DocumentService

class EnhancedAgentService(BaseAgentService):
    """
    Extensión de tu AgentService que integra capacidades de análisis documental
    manteniendo la arquitectura multi-agente existente.
    """
    
    def __init__(self):
        super().__init__()
        self.document_service = DocumentService()
    
    async def process_query_with_documents(
        self,
        query: str,
        document_ids: List[str],
        analysis_type: str = "comprehensive"
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Procesa una consulta utilizando documentos previamente subidos.
        Esto mantiene tu arquitectura multi-agente pero añade contexto documental.
        """
        
        # Recuperar documentos por IDs
        documents = []
        for doc_id in document_ids:
            doc_metadata = await self.document_service.get_document_by_id(doc_id)
            if doc_metadata:
                documents.append(doc_metadata)
            else:
                logger.warning(f"Documento {doc_id} no encontrado o expirado")
        
        if not documents:
            raise ValueError("Ninguno de los documentos especificados está disponible")
        
        # Construir contexto documental para tu sistema multi-agente
        document_context = self._build_document_context(documents, analysis_type)
        
        # Crear consulta enriquecida que tu orquestador puede procesar
        enriched_query = f"""{query}

CONTEXTO DOCUMENTAL:
{document_context}

INSTRUCCIONES ESPECIALES:
- Utiliza la herramienta perform_gap_analysis si se solicita análisis GAP
- Considera el contenido de todos los documentos proporcionados
- Genera respuestas basadas en la combinación de la base de conocimiento y los documentos
"""
        
        # Usar tu sistema multi-agente existente
        response, metadata = await self.process_query(enriched_query)
        
        # Enriquecer metadatos con información documental
        enhanced_metadata = metadata or {}
        enhanced_metadata.update({
            "documents_analyzed": len(documents),
            "document_metadata": [
                {
                    "document_id": doc.document_id,
                    "filename": doc.original_filename,
                    "content_type": doc.content_type,
                    "text_length": doc.extracted_text_length
                }
                for doc in documents
            ],
            "analysis_type": analysis_type
        })
        
        return response, enhanced_metadata
    
    def _build_document_context(
        self, 
        documents: List[DocumentMetadata], 
        analysis_type: str
    ) -> str:
        """Construye el contexto documental para el análisis."""
        
        context_parts = []
        
        for i, doc in enumerate(documents, 1):
            context_parts.append(f"""
--- DOCUMENTO {i}: {doc.original_filename} ---
Tipo: {doc.content_type}
Tamaño: {doc.file_size} bytes
Contenido extraído ({doc.extracted_text_length} caracteres):

{doc.extracted_text}
""")
        
        return "\n".join(context_parts)