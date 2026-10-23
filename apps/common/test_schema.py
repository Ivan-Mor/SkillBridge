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
    "/api/friends/",
    "/api/friends/requests/",
    "/api/skill-requests/moderation/",
    "/api/matches/",
]

# Публичные: Authorization-заголовок не нужен → jwtAuth в security быть не должно.
PUBLIC_OPS = {
    "/api/auth/register/": "post",
    "/api/auth/activate/": "post",
    "/api/auth/password/reset/confirm/": "post",
    "/api/auth/refresh/": "post",
    "/api/auth/verify/": "post",
}

# Защищённые: jwtAuth обязателен.
PROTECTED_OPS = {
    "/api/auth/me/": "get",
    "/api/auth/logout/": "post",
    "/api/certificates/{id}/": "delete",
}


@pytest.fixture
def api_client():
    return APIClient()


def _security(resp, path, method):
    return resp.data["paths"][path][method].get("security", [])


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
def test_matches_schema_includes_friend_fields(api_client):
    """MatchSerializer — не модельный: без явного responses в
    @extend_schema схема ответа /api/matches/ пустеет. Фиксируем
    is_friend и categories (список) в контракте."""
    resp = api_client.get(URL_SCHEMA)
    schemas = resp.data["components"]["schemas"]
    assert "is_friend" in schemas["Match"]["properties"]
    assert "categories" in schemas["SkillBrief"]["properties"]


@pytest.mark.django_db
def test_public_endpoints_have_no_jwt_requirement(api_client):
    """Глобальный SECURITY в SPECTACULAR_SETTINGS проставлял jwtAuth и
    публичным эндпоинтам — регрессию ловим здесь."""
    resp = api_client.get(URL_SCHEMA)
    for path, method in PUBLIC_OPS.items():
        assert not any("jwtAuth" in s for s in _security(resp, path, method)), (
            f"{method.upper()} {path}: публичный, но в схеме требует jwtAuth"
        )


@pytest.mark.django_db
def test_protected_endpoints_require_jwt(api_client):
    resp = api_client.get(URL_SCHEMA)
    for path, method in PROTECTED_OPS.items():
        assert any("jwtAuth" in s for s in _security(resp, path, method)), (
            f"{method.upper()} {path}: защищённый, но в схеме без jwtAuth"
        )


@pytest.mark.django_db
def test_swagger_ui_page(api_client):
    resp = api_client.get(URL_SWAGGER_UI)
    assert resp.status_code == 200
    assert b"swagger" in resp.content.lower()


@pytest.mark.django_db
def test_redoc_page(api_client):
    resp = api_client.get(URL_REDOC)
    assert resp.status_code == 200
