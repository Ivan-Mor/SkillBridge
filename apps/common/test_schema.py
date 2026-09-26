import pytest
from rest_framework.test import APIClient

URL_SCHEMA = "/api/schema/"
URL_SWAGGER_UI = "/api/schema/swagger-ui/"
URL_REDOC = "/api/schema/redoc/"

# Эндпоинты, которые обязаны попасть в OpenAPI-схему.
REQUIRED_PATHS = [
    "/api/auth/login/",
    "/api/auth/refresh/",
    "/api/auth/register/",
    "/api/auth/me/",
    "/api/skills/",
]


@pytest.fixture
def api_client():
    return APIClient()


@pytest.mark.django_db
def test_openapi_schema_is_served_without_auth(api_client):
    """Схема публичная (SERVE_PERMISSIONS по умолчанию AllowAny): иначе
    IsAuthenticated из DEFAULT_PERMISSION_CLASSES отрежет и docs."""
    resp = api_client.get(URL_SCHEMA)
    assert resp.status_code == 200
    assert "openapi" in resp.data


@pytest.mark.django_db
def test_openapi_schema_contains_core_endpoints(api_client):
    resp = api_client.get(URL_SCHEMA)
    documented = resp.data["paths"].keys()
    missing = [p for p in REQUIRED_PATHS if p not in documented]
    assert not missing, f"нет в схеме: {missing}"


@pytest.mark.django_db
def test_swagger_ui_page(api_client):
    resp = api_client.get(URL_SWAGGER_UI)
    assert resp.status_code == 200
    assert b"swagger" in resp.content.lower()


@pytest.mark.django_db
def test_redoc_page(api_client):
    resp = api_client.get(URL_REDOC)
    assert resp.status_code == 200
