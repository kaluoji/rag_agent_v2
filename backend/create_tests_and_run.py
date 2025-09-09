#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Script para crear todos los archivos de test y ejecutarlos con coverage.
Colócalo en la raíz del backend (paralelo a la carpeta app/).
"""

from pathlib import Path
import subprocess
import sys
import textwrap

# ---------------------------------------------------------------------
# Contenido de los tests a crear
# ---------------------------------------------------------------------

tests_to_create = {
    'test_main.py': '''"""
Tests para app/main.py
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
import os

# Variables de entorno de test
os.environ["TESTING"] = "true"
os.environ["ENVIRONMENT"] = "development"

@pytest.fixture
def mock_settings():
    with patch('app.main.settings') as mock:
        mock.PROJECT_NAME = "RAG Agent API"
        mock.PROJECT_DESCRIPTION = "Test API"
        mock.VERSION = "1.0.0"
        mock.CORS_ORIGINS = ["http://localhost:3000"]
        mock.REPORTS_DIR = "./test_reports"
        mock.STATIC_DIR = "./test_static"
        yield mock

@pytest.fixture
def client(mock_settings):
    with patch('app.main.ConnectionManager'):
        from app.main import app
        return TestClient(app)

def test_root_endpoint(client):
    """Test del endpoint raíz"""
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "Bienvenido a la API de AgentIA"}

def test_api_test_endpoint(client):
    """Test del endpoint de prueba"""
    response = client.get("/api/test")
    assert response.status_code == 200
    assert response.json() == {"message": "Conexión exitosa con el backend"}

def test_cors_middleware_configured(mock_settings):
    """Test que CORS está configurado"""
    from app.main import app
    assert len(app.user_middleware) > 0

def test_websocket_endpoint():
    """Test del endpoint WebSocket"""
    from app.main import app
    routes = [route.path for route in app.routes]
    assert "/ws/report" in routes

def test_404_for_api_routes(client):
    """Rutas API inexistentes devuelven 404"""
    response = client.get("/api/nonexistent")
    assert response.status_code == 404
''',

    'test_api_health.py': '''"""
Tests para app/api/health.py
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock

@pytest.fixture
def client():
    with patch('app.main.ConnectionManager'):
        from app.main import app
        return TestClient(app)

def test_health_check_success(client):
    """Test health check exitoso"""
    with patch('app.api.health.get_health_check', new_callable=AsyncMock) as mock_health:
        mock_health.return_value = {
            "status": "healthy",
            "timestamp": 1234567890,
            "checks": {"database": "healthy", "redis": "healthy"}
        }
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"

def test_health_check_with_details(client):
    """Test health check con detalles"""
    with patch('app.api.health.get_health_check', new_callable=AsyncMock) as mock_health:
        mock_health.return_value = {
            "status": "healthy",
            "timestamp": 1234567890,
            "checks": {"database": "healthy", "redis": "healthy"},
            "details": {"uptime": 1000}
        }
        response = client.get("/api/health?details=true")
        assert response.status_code == 200

def test_readiness_check(client):
    """Test readiness"""
    with patch('app.api.health.get_readiness_check', new_callable=AsyncMock) as mock_ready:
        mock_ready.return_value = {"status": "healthy", "timestamp": 1234567890}
        response = client.get("/api/ready")
        assert response.status_code == 200

def test_liveness_check(client):
    """Test liveness"""
    with patch('app.api.health.get_liveness_check', new_callable=AsyncMock) as mock_live:
        mock_live.return_value = {"status": "healthy", "timestamp": 1234567890}
        response = client.get("/api/live")
        assert response.status_code == 200

def test_version_endpoint(client):
    """Test version endpoint"""
    response = client.get("/api/version")
    assert response.status_code == 200
    data = response.json()
    assert "version" in data
    assert "name" in data
    assert "environment" in data
''',

    'test_api_query.py': '''"""
Tests para app/api/query.py
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock, AsyncMock

@pytest.fixture
def client():
    with patch('app.main.ConnectionManager'):
        from app.main import app
        return TestClient(app)

@pytest.fixture
def mock_agent_service():
    """Mock del servicio de agente"""
    with patch('app.api.query.get_agent_service') as mock:
        service = MagicMock()
        service.process_query = AsyncMock(return_value=(
            "Respuesta de prueba",
            {"agent_used": "test_agent", "confidence": 0.95}
        ))
        mock.return_value = service
        yield service

def test_process_query_success(client, mock_agent_service):
    """Procesamiento exitoso de query"""
    response = client.post("/api/query", json={"query": "¿Cuál es la normativa aplicable?"})
    assert response.status_code == 200
    data = response.json()
    assert "response" in data
    assert "query_id" in data
    assert "timestamp" in data
    assert data["query"] == "¿Cuál es la normativa aplicable?"

def test_process_query_empty(client):
    """Query vacía -> 422/400"""
    response = client.post("/api/query", json={"query": ""})
    assert response.status_code in [422, 400]

def test_process_query_with_documents(client, mock_agent_service):
    """Query con documentos"""
    response = client.post(
        "/api/query/with-documents",
        json={
            "query": "Analiza este documento",
            "documents": [{
                "name": "test.pdf",
                "type": "application/pdf",
                "content": "VGVzdCBjb250ZW50",
                "size": 1024
            }]
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert "response" in data
    assert "query_id" in data

def test_process_query_service_error(client):
    """Fallo en servicio -> 500"""
    with patch('app.api.query.get_agent_service') as mock:
        service = MagicMock()
        service.process_query = AsyncMock(side_effect=Exception("Service error"))
        mock.return_value = service
        response = client.post("/api/query", json={"query": "Test query"})
        assert response.status_code == 500
        assert "Error al procesar" in response.json()["detail"]
''',

    'test_api_report.py': '''"""
Tests para app/api/report.py
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock, AsyncMock
import uuid

@pytest.fixture
def client():
    with patch('app.main.ConnectionManager'):
        from app.main import app
        return TestClient(app)

@pytest.fixture
def mock_report_service():
    with patch('app.api.report.get_report_service') as mock:
        service = MagicMock()
        service.generate_report = AsyncMock()
        service.get_report_info = AsyncMock()
        service.get_report_html = AsyncMock(return_value="<html><body>OK</body></html>")
        mock.return_value = service
        yield service

def test_generate_report(client, mock_report_service):
    """Generación de reporte"""
    with patch('app.api.report.get_agent_service'):
        response = client.post(
            "/api/report/generate",
            json={"query": "Genera un reporte de normativas", "format": "docx"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "report_id" in data
        assert data["status"] == "generating"

def test_get_report_status_ready(client, mock_report_service):
    """Estado del reporte listo"""
    report_id = uuid.uuid4()
    mock_report_service.get_report_info.return_value = {
        "report_id": str(report_id),
        "status": "ready",
        "query": "Test query",
        "timestamp": "2024-01-01T00:00:00"
    }
    resp = client.get(f"/api/report/{report_id}")
    assert resp.status_code == 200

def test_get_report_status_not_found(client, mock_report_service):
    """Reporte no encontrado"""
    report_id = uuid.uuid4()
    mock_report_service.get_report_info.return_value = None
    resp = client.get(f"/api/report/{report_id}")
    assert resp.status_code == 404

def test_preview_report_html(client, mock_report_service):
    """Preview HTML del reporte"""
    report_id = uuid.uuid4()
    resp = client.get(f"/api/report/preview/{report_id}")
    assert resp.status_code == 200
    assert "html" in resp.text.lower()
''',

    'test_service_agent.py': r'''"""
Tests para app/services/agent_service.py
"""
import pytest
from unittest.mock import patch, MagicMock

class TestAgentService:
    @pytest.fixture
    def mock_dependencies(self):
        with patch('app.services.agent_service.create_client') as mock_supabase, \
             patch('app.services.agent_service.AsyncOpenAI') as mock_openai:
            mock_supabase.return_value = MagicMock()
            mock_openai.return_value = MagicMock()
            yield {'supabase': mock_supabase, 'openai': mock_openai}
    
    def test_agent_service_initialization(self, mock_dependencies):
        """Inicialización"""
        from app.services.agent_service import AgentService
        service = AgentService()
        assert service is not None
        assert service.supabase is not None
        assert service.openai_client is not None
    
    @pytest.mark.asyncio
    async def test_process_query(self, mock_dependencies):
        """Procesamiento de query"""
        with patch('app.services.agent_service.process_orchestrator_query') as mock_orchestrator:
            mock_result = MagicMock()
            mock_result.response = "Test response"
            mock_result.agent_used = "test_agent"
            mock_result.query_info = None
            mock_result.additional_info = None
            mock_orchestrator.return_value = mock_result
            
            from app.services.agent_service import AgentService
            service = AgentService()
            response, metadata = await service.process_query("Test query")
            assert response == "Test response"
            assert metadata["agent_used"] == "test_agent"
    
    def test_get_agent_service_singleton(self, mock_dependencies):
        """Singleton"""
        from app.services.agent_service import get_agent_service
        s1 = get_agent_service()
        s2 = get_agent_service()
        assert s1 is s2
''',

    'test_service_report.py': r'''"""
Tests para app/services/report_service.py
"""
import pytest
from unittest.mock import patch, MagicMock, AsyncMock, mock_open
import uuid
import json

class TestReportService:
    @pytest.fixture
    def mock_dependencies(self):
        with patch('app.services.report_service.AsyncOpenAI') as mock_openai, \
             patch('app.services.report_service.os.makedirs'):
            mock_openai.return_value = MagicMock()
            yield mock_openai
    
    def test_report_service_initialization(self, mock_dependencies):
        """Inicialización"""
        from app.services.report_service import ReportService
        service = ReportService()
        assert service is not None
        assert service.openai_client is not None
    
    @pytest.mark.asyncio
    async def test_generate_report(self, mock_dependencies):
        """Generación de reporte"""
        with patch('app.services.report_service.process_report_query') as mock_process:
            mock_result = MagicMock()
            mock_result.file_path = "/path/to/report.docx"
            mock_result.message = "Report generated"
            mock_process.return_value = mock_result
            
            from app.services.report_service import ReportService
            service = ReportService()
            service._save_report_info = AsyncMock()
            service._generate_html_preview = AsyncMock(return_value="<html></html>")
            report_id = uuid.uuid4()
            await service.generate_report("Test query", report_id)
            mock_process.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_get_report_info(self, mock_dependencies):
        """Lectura de info de reporte"""
        report_id = uuid.uuid4()
        report_data = {
            "report_id": str(report_id),
            "query": "Test query",
            "status": "ready",
            "timestamp": "2024-01-01T00:00:00"
        }
        with patch('builtins.open', mock_open(read_data=json.dumps(report_data))), \
             patch('os.path.exists', return_value=True):
            from app.services.report_service import ReportService
            service = ReportService()
            result = await service.get_report_info(report_id)
            assert result is not None
            assert str(result.report_id) == str(report_id)
''',

    'test_service_document.py': r'''"""
Tests para app/services/document_service.py
"""
import pytest
from unittest.mock import patch, MagicMock, AsyncMock, mock_open
from fastapi import UploadFile

class TestDocumentService:
    @pytest.fixture
    def mock_upload_file(self):
        """Mock de UploadFile"""
        file = MagicMock(spec=UploadFile)
        file.filename = "test.pdf"
        file.content_type = "application/pdf"
        file.read = AsyncMock(return_value=b"test content")
        file.seek = AsyncMock()
        return file
    
    def test_document_service_initialization(self):
        """Inicialización"""
        with patch('os.makedirs'):
            from app.services.document_service import DocumentService
            service = DocumentService()
            assert service is not None
    
    @pytest.mark.asyncio
    async def test_upload_and_process_documents(self, mock_upload_file):
        """Subida y procesamiento de documentos"""
        with patch('os.makedirs'), \
             patch('builtins.open', mock_open()), \
             patch('app.services.document_service.DocumentService._validate_file_security') as mock_validate, \
             patch('app.services.document_service.DocumentService._extract_text_from_file') as mock_extract:
            
            mock_validate.return_value = None
            mock_extract.return_value = "Extracted text"
            
            from app.services.document_service import DocumentService
            service = DocumentService()
            service._save_document_metadata = AsyncMock()
            
            result = await service.upload_and_process_documents(
                files=[mock_upload_file],
                user_id="test_user"
            )
            assert len(result) == 1
            assert result[0].original_filename == "test.pdf"
''',

    'test_api_routes.py': '''"""
Tests para app/api/routes.py
"""
def test_api_router_configuration():
    """Router API incluye rutas esperadas"""
    from app.api.routes import api_router
    assert api_router is not None
    routes = [route.path for route in api_router.routes]
    assert any("/health" in route for route in routes)
    assert any("/auth" in route for route in routes)
    assert any("/query" in route for route in routes)
    assert any("/report" in route for route in routes)
'''
}

# ---------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------

def create_test_files():
    """Crea todos los archivos de test bajo tests/"""
    test_dir = Path('tests')
    test_dir.mkdir(exist_ok=True)
    created = []
    for filename, content in tests_to_create.items():
        filepath = test_dir / filename
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        created.append(filename)
        print(f"✅ Creado: {filepath}")
    return created

def ensure_pytest_ini():
    """Crea un pytest.ini mínimo para pytest-asyncio (si no existe)."""
    ini_path = Path('pytest.ini')
    if not ini_path.exists():
        ini_content = textwrap.dedent("""\
            [pytest]
            asyncio_mode = auto
        """)
        ini_path.write_text(ini_content, encoding='utf-8')
        print("🛠️  Creado pytest.ini con asyncio_mode=auto")

def run_coverage_test():
    """Ejecuta los tests con coverage y reporte HTML."""
    print("\n📊 Ejecutando tests con coverage...")
    print("=" * 60)
    result = subprocess.run(
        [sys.executable, "-m", "pytest",
         "--cov=app",
         "--cov-report=term-missing",
         "--cov-report=html",
         "-v"],
        capture_output=True,
        text=True
    )
    print(result.stdout)
    if result.stderr:
        print(result.stderr)
    return result.returncode

def analyze_coverage():
    """Analiza el coverage resultante (salida simplificada)."""
    print("\n📈 Análisis de Coverage:")
    print("-" * 40)
    result = subprocess.run(
        [sys.executable, "-m", "pytest",
         "--cov=app",
         "--cov-report=term:skip-covered",
         "-q"],
        capture_output=True,
        text=True
    )
    print(result.stdout)
    # Intento de extracción de % desde salida TOTAL (no siempre disponible).
    for line in result.stdout.splitlines():
        if "TOTAL" in line and "%" in line:
            parts = line.split()
            coverage = parts[-1]
            print(f"📊 Coverage Total: {coverage}")
            try:
                percent = int(coverage.rstrip('%'))
                if percent >= 70:
                    print("🎉 ¡Objetivo alcanzado! Coverage >= 70%")
                elif percent >= 60:
                    print("✅ Buen progreso. Coverage >= 60%")
                elif percent >= 50:
                    print("📈 Mejorando. Coverage >= 50%")
                else:
                    print(f"⚠️  Coverage actual: {percent}%")
            except Exception:
                pass
            break

# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

if __name__ == "__main__":
    print("🚀 CREANDO SUITE DE TESTS PARA AUMENTAR COVERAGE")
    print("=" * 60)

    # Crear pytest.ini si no existe (mejora estabilidad de tests async)
    ensure_pytest_ini()

    # Crear archivos de test
    files = create_test_files()
    print(f"\n✅ {len(files)} archivos de test creados en ./tests")

    # Ejecutar tests con coverage
    print("\n🧪 Ejecutando tests...")
    exit_code = run_coverage_test()

    # Analizar coverage (salida resumida)
    analyze_coverage()

    # Salida con el mismo exit code que pytest (útil para CI)
    sys.exit(exit_code)
