import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from mealie.core.config import get_app_settings
from tests.utils import api_routes
from tests.utils.factories import random_email, random_int, random_string

TOKEN_URL = "https://login.example.com/token"


@pytest.fixture(autouse=True)
def token_endpoint_settings(monkeypatch: MonkeyPatch):
    monkeypatch.setenv("TOKEN_ENDPOINT_AUTH_ENABLED", "true")
    monkeypatch.setenv("TOKEN_ENDPOINT_URL", TOKEN_URL)
    get_app_settings.cache_clear()
    yield
    get_app_settings.cache_clear()


def test_login_and_password_change_refused(api_client: TestClient, monkeypatch: MonkeyPatch):
    username, password, email = random_string(10), random_string(12), random_email()
    claims = {"sub": random_int(1, 10**9), "email": email, "name": random_string(10)}

    def endpoint(url: str, json: dict, timeout: float) -> httpx.Response:
        if json != {"username": username, "password": password}:
            return httpx.Response(403)
        token = jwt.encode(claims, "key-the-provider-never-checks-0123456789", algorithm="HS256")
        return httpx.Response(200, json={"token": token})

    monkeypatch.setattr(httpx, "post", endpoint)

    response = api_client.post(api_routes.auth_token, data={"username": username, "password": password})
    assert response.status_code == 200
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    response = api_client.get(api_routes.users_self, headers=headers)
    assert response.status_code == 200
    assert response.json()["email"] == email
    assert response.json()["authMethod"] == "TokenEndpoint"

    response = api_client.put(
        api_routes.users_password,
        json={"currentPassword": password, "newPassword": random_string(12)},
        headers=headers,
    )
    assert response.status_code == 400

    response = api_client.post(api_routes.auth_token, data={"username": username, "password": "wrong"})
    assert response.status_code == 401
