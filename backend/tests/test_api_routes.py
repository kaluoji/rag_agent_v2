"""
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
