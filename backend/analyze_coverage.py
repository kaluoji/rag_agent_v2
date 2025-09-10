#!/usr/bin/env python
"""
Script para analizar el coverage actual y generar un plan de tests
"""
import os
from pathlib import Path
import ast

def analyze_python_file(filepath):
    """Analiza un archivo Python y extrae información sobre funciones y clases"""
    with open(filepath, 'r', encoding='utf-8') as f:
        try:
            tree = ast.parse(f.read())
        except:
            return None
    
    functions = []
    classes = []
    
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            if not node.name.startswith('_'):
                functions.append(node.name)
        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)
    
    return {
        'functions': functions,
        'classes': classes,
        'total_items': len(functions) + len(classes)
    }

def scan_untested_files():
    """Escanea archivos sin tests"""
    untested = {
        'api': [],
        'services': [],
        'core': [],
        'main': [],  # Añadido para app/main.py
        'other': []
    }
    
    # Archivos que sabemos que tienen 0% coverage
    zero_coverage = [
        'app/api/query.py',
        'app/api/document_endpoints.py',
        'app/api/health.py',
        'app/api/report.py',
        'app/services/agent_service.py',
        'app/services/document_service.py',
        'app/services/enhanced_agent_service.py',
        'app/services/report_service.py',
        'app/services/user_service.py',
        'app/main.py'
    ]
    
    for filepath in zero_coverage:
        file_path = Path(filepath)
        if file_path.exists():
            info = analyze_python_file(file_path)
            if info:
                # Determinar categoría correctamente
                if filepath == 'app/main.py':
                    category = 'main'
                elif '/api/' in filepath:
                    category = 'api'
                elif '/services/' in filepath:
                    category = 'services'
                elif '/core/' in filepath:
                    category = 'core'
                else:
                    category = 'other'
                    
                untested[category].append({
                    'file': filepath,
                    'info': info
                })
    
    return untested

def generate_test_template(filepath, info):
    """Genera un template de test para un archivo"""
    module_name = Path(filepath).stem
    test_name = f"test_{module_name}.py"
    
    # Determinar imports necesarios según el tipo de archivo
    if '/api/' in filepath:
        imports = """from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)"""
    elif '/services/' in filepath:
        imports = """from unittest.mock import AsyncMock"""
    else:
        imports = ""
    
    template = f'''"""
Tests para {filepath}
Coverage objetivo: 80%+
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
{imports}

# TODO: Importar el módulo a testear
# from {filepath.replace("/", ".").replace(".py", "")} import ...

'''
    
    if info['classes']:
        for class_name in info['classes'][:3]:  # Solo las primeras 3 clases
            template += f'''
class Test{class_name}:
    """Tests para {class_name}"""
    
    def setup_method(self):
        """Setup para cada test"""
        # TODO: Inicializar mocks y fixtures
        pass
    
    def test_{class_name.lower()}_initialization(self):
        """Test de inicialización de {class_name}"""
        # TODO: Implementar test
        assert True
'''
    
    if info['functions']:
        template += '''
class TestFunctions:
    """Tests para funciones del módulo"""
'''
        for func_name in info['functions'][:5]:  # Primeras 5 funciones
            template += f'''
    def test_{func_name}(self):
        """Test para {func_name}"""
        # TODO: Implementar test
        assert True
'''
    
    return test_name, template

def calculate_coverage_impact(untested):
    """Calcula el impacto estimado en coverage"""
    impacts = {
        'api': 20,      # Los endpoints suelen dar mucho coverage
        'services': 15, # Los servicios son importantes
        'main': 10,     # Main.py es crucial
        'core': 5,      # Core ya tiene algo de coverage
        'other': 5
    }
    
    total_impact = 0
    for category, files in untested.items():
        if files:
            # Estimar basado en número de archivos y complejidad
            file_count = len(files)
            category_impact = impacts.get(category, 5)
            total_impact += (category_impact * file_count) / 10
    
    return total_impact

def main():
    print("📊 ANÁLISIS DE COVERAGE\n")
    print("=" * 60)
    
    untested = scan_untested_files()
    
    total_files = 0
    total_items = 0
    priority_files = []
    
    for category, files in untested.items():
        if files:
            print(f"\n📁 {category.upper()}")
            print("-" * 40)
            for file_info in files:
                filepath = file_info['file']
                info = file_info['info']
                item_count = info['total_items']
                
                print(f"  📄 {filepath}")
                print(f"     - Funciones: {len(info['functions'])}")
                print(f"     - Clases: {len(info['classes'])}")
                print(f"     - Total items: {item_count}")
                
                total_files += 1
                total_items += item_count
                
                # Agregar a lista de prioridad
                priority_files.append({
                    'file': filepath,
                    'items': item_count,
                    'category': category
                })
    
    # Ordenar por prioridad (más items = mayor prioridad)
    priority_files.sort(key=lambda x: x['items'], reverse=True)
    
    estimated_impact = calculate_coverage_impact(untested)
    
    print("\n" + "=" * 60)
    print(f"📈 RESUMEN:")
    print(f"  - Archivos sin tests: {total_files}")
    print(f"  - Items a testear: {total_items}")
    print(f"  - Coverage actual: 34%")
    print(f"  - Coverage estimado con tests: ~{34 + estimated_impact:.0f}%")
    
    print("\n🎯 TOP 5 ARCHIVOS PRIORITARIOS (por complejidad):")
    for i, file_info in enumerate(priority_files[:5], 1):
        print(f"  {i}. {file_info['file']} ({file_info['items']} items)")
    
    # Generar template de ejemplo para el archivo más prioritario
    if priority_files:
        print("\n📝 GENERANDO TEMPLATE DE EJEMPLO...")
        
        test_dir = Path('tests')
        test_dir.mkdir(exist_ok=True)
        
        # Tomar el archivo con más items
        top_file = priority_files[0]['file']
        if Path(top_file).exists():
            info = analyze_python_file(top_file)
            if info:
                test_name, template = generate_test_template(top_file, info)
                
                print(f"\n✅ Template generado para: {top_file}")
                print(f"   Archivo de test sugerido: tests/{test_name}")
                print("\nEjemplo de contenido:")
                print("-" * 40)
                print(template[:800])
                print("..." if len(template) > 800 else "")
                
                # Guardar el template
                output_path = test_dir / f"{test_name}.template"
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(template)
                print(f"\n💾 Template guardado en: {output_path}")
    
    print("\n💡 SIGUIENTES PASOS:")
    print("  1. Revisa el template generado")
    print("  2. Completa los TODOs con la lógica de test")
    print("  3. Ejecuta: pytest tests/{nombre_test}.py -v")
    print("  4. Verifica nuevo coverage: pytest --cov=app --cov-report=term")

if __name__ == "__main__":
    main()