from datetime import UTC, datetime

import httpx
import jwt
import pytest
from pytest import MonkeyPatch

from mealie.core.config import get_app_settings
from mealie.core.exceptions import UserLockedOut
from mealie.core.security.providers.token_endpoint_provider import TokenEndpointProvider, first_value
from mealie.core.security.security import get_auth_provider
from mealie.db.models.users.users import AuthMethod
from mealie.repos.all_repositories import get_repositories
from mealie.schema.user.auth import CredentialsRequest, CredentialsRequestForm
from mealie.services.user_services.password_reset_service import PasswordResetService
from tests.utils.factories import random_email, random_int, random_string
from tests.utils.fixture_schemas import TestUser

TOKEN_URL = "https://login.example.com/token"


@pytest.fixture(autouse=True)
def token_endpoint_settings(monkeypatch: MonkeyPatch):
    """Enable the token endpoint with field names shaped like a typical WordPress JWT plugin."""
    monkeypatch.setenv("TOKEN_ENDPOINT_AUTH_ENABLED", "true")
    monkeypatch.setenv("TOKEN_ENDPOINT_URL", TOKEN_URL)
    monkeypatch.setenv("TOKEN_ENDPOINT_TOKEN_FIELD", "jwt.token")
    monkeypatch.setenv("TOKEN_ENDPOINT_ID_CLAIM", "user_id")
    monkeypatch.setenv("TOKEN_ENDPOINT_EMAIL_FIELDS", "body.user.data.user_email,claim.email")
    monkeypatch.setenv("TOKEN_ENDPOINT_NAME_FIELDS", "body.user.data.display_name,claim.display_name")
    get_app_settings.cache_clear()
    yield
    get_app_settings.cache_clear()


class FakeEndpoint:
    """Stands in for httpx.post: accepts one username and password and records every call."""

    def __init__(self, username: str, password: str, claims: dict, profile: dict | None = None, status: int = 200):
        self.username = username
        self.password = password
        self.claims = claims
        self.profile = profile
        self.status = status
        self.calls: list[dict] = []

    def __call__(self, url: str, json: dict, timeout: float) -> httpx.Response:
        self.calls.append(json)
        assert url == TOKEN_URL
        if self.status != 200 or json != {"username": self.username, "password": self.password}:
            return httpx.Response(self.status if self.status != 200 else 403, json={"code": "denied"})

        body: dict = {
            "jwt": {"token": jwt.encode(self.claims, "key-the-provider-never-checks-0123456789", algorithm="HS256")}
        }
        if self.profile is not None:
            body["user"] = {"data": self.profile}
        return httpx.Response(200, json=body)


def fake_endpoint(monkeypatch: MonkeyPatch, **kwargs) -> FakeEndpoint:
    endpoint = FakeEndpoint(**kwargs)
    monkeypatch.setattr(httpx, "post", endpoint)
    return endpoint


def new_identity() -> dict:
    return {
        "username": random_string(10),
        "password": random_string(12),
        "external_id": random_int(1, 10**9),
        "email": random_email(),
        "name": random_string(10),
    }


def provider(session, username: str, password: str) -> TokenEndpointProvider:
    return TokenEndpointProvider(session, CredentialsRequest(username=username, password=password))


def test_first_value_tries_places_in_order():
    body = {"user": {"data": {"user_email": " "}}}
    claims = {"email": "a@example.com"}
    assert first_value("body.user.data.user_email,claim.email", body, claims) == "a@example.com"
    assert first_value("body.missing,claim.missing", body, claims) is None


def test_auth_provider_is_selected_when_ready():
    form = CredentialsRequestForm(username="someone", password="secret", remember_me=False)
    assert isinstance(get_auth_provider(None, form), TokenEndpointProvider)


def test_plain_http_url_is_refused(monkeypatch: MonkeyPatch):
    monkeypatch.setenv("TOKEN_ENDPOINT_URL", "http://login.example.com/token")
    get_app_settings.cache_clear()
    assert not get_app_settings().TOKEN_ENDPOINT_AUTH_READY


def test_creates_new_user(monkeypatch: MonkeyPatch, unique_user: TestUser):
    me = new_identity()
    fake_endpoint(
        monkeypatch,
        username=me["username"],
        password=me["password"],
        claims={"user_id": me["external_id"]},
        profile={"user_email": me["email"], "display_name": me["name"]},
    )

    assert provider(unique_user.repos.session, me["username"], me["password"]).authenticate() is not None

    repos = get_repositories(unique_user.repos.session, group_id=None, household_id=None)
    user = repos.users.get_one(str(me["external_id"]), "external_id")
    assert user is not None
    assert user.auth_method == AuthMethod.TOKEN_ENDPOINT
    assert user.username == me["username"]
    assert user.email == me["email"]
    assert user.full_name == me["name"]
    assert user.admin is False


def test_claims_fall_back_when_body_has_no_profile(monkeypatch: MonkeyPatch, unique_user: TestUser):
    me = new_identity()
    fake_endpoint(
        monkeypatch,
        username=me["username"],
        password=me["password"],
        claims={"user_id": me["external_id"], "email": me["email"], "display_name": me["name"]},
    )

    assert provider(unique_user.repos.session, me["username"], me["password"]).authenticate() is not None

    repos = get_repositories(unique_user.repos.session, group_id=None, household_id=None)
    user = repos.users.get_one(str(me["external_id"]), "external_id")
    assert user is not None
    assert user.email == me["email"]


def test_matches_on_external_id_and_updates_details(monkeypatch: MonkeyPatch, unique_user: TestUser):
    me = new_identity()
    session = unique_user.repos.session
    endpoint = fake_endpoint(
        monkeypatch,
        username=me["username"],
        password=me["password"],
        claims={"user_id": me["external_id"]},
        profile={"user_email": me["email"], "display_name": me["name"]},
    )
    assert provider(session, me["username"], me["password"]).authenticate() is not None

    # the outside service changed the email and the name; the next login carries them over
    endpoint.profile = {"user_email": random_email(), "display_name": random_string(10)}
    assert provider(session, me["username"], me["password"]).authenticate() is not None

    repos = get_repositories(session, group_id=None, household_id=None)
    user = repos.users.get_one(str(me["external_id"]), "external_id")
    assert user is not None
    assert user.email == endpoint.profile["user_email"]
    assert user.full_name == endpoint.profile["display_name"]


def test_claims_hand_made_account_by_email(monkeypatch: MonkeyPatch, unique_user_fn_scoped: TestUser):
    me = new_identity()
    fake_endpoint(
        monkeypatch,
        username=unique_user_fn_scoped.email,
        password=me["password"],
        claims={"user_id": me["external_id"]},
        profile={"user_email": unique_user_fn_scoped.email, "display_name": me["name"]},
    )

    # the Mealie password is wrong for this account, the outside one is right
    assert (
        provider(unique_user_fn_scoped.repos.session, unique_user_fn_scoped.email, me["password"]).authenticate()
        is not None
    )

    repos = get_repositories(unique_user_fn_scoped.repos.session, group_id=None, household_id=None)
    user = repos.users.get_one(unique_user_fn_scoped.user_id)
    assert user is not None
    assert user.auth_method == AuthMethod.TOKEN_ENDPOINT
    assert user.external_id == str(me["external_id"])
    assert user.login_attemps == 0

    # the old Mealie password stops working
    assert (
        provider(
            unique_user_fn_scoped.repos.session, unique_user_fn_scoped.username, unique_user_fn_scoped.password
        ).authenticate()
        is None
    )


def test_mealie_password_is_not_sent_to_endpoint(monkeypatch: MonkeyPatch, unique_user: TestUser):
    endpoint = fake_endpoint(
        monkeypatch, username="nobody", password="nothing", claims={"user_id": random_int(1, 10**9)}
    )

    assert provider(unique_user.repos.session, unique_user.username, unique_user.password).authenticate() is not None
    assert endpoint.calls == []


def test_does_not_link_account_of_another_kind(monkeypatch: MonkeyPatch, unique_user: TestUser):
    me = new_identity()
    repos = get_repositories(unique_user.repos.session, group_id=None, household_id=None)
    other = repos.users.create(
        {
            "username": random_string(10),
            "password": "LDAP",
            "full_name": random_string(10),
            "email": me["email"],
            "admin": False,
            "auth_method": AuthMethod.LDAP,
        }
    )
    fake_endpoint(
        monkeypatch,
        username=me["username"],
        password=me["password"],
        claims={"user_id": me["external_id"], "email": me["email"]},
    )

    assert provider(unique_user.repos.session, me["username"], me["password"]).authenticate() is None
    user = repos.users.get_one(other.id)
    assert user is not None
    assert user.auth_method == AuthMethod.LDAP
    assert user.external_id is None


def test_signup_disabled(monkeypatch: MonkeyPatch, unique_user: TestUser):
    monkeypatch.setenv("TOKEN_ENDPOINT_SIGNUP_ENABLED", "false")
    get_app_settings.cache_clear()
    me = new_identity()
    fake_endpoint(
        monkeypatch,
        username=me["username"],
        password=me["password"],
        claims={"user_id": me["external_id"], "email": me["email"]},
    )

    assert provider(unique_user.repos.session, me["username"], me["password"]).authenticate() is None


def test_wrong_password_is_refused(monkeypatch: MonkeyPatch, unique_user: TestUser):
    me = new_identity()
    fake_endpoint(
        monkeypatch,
        username=me["username"],
        password=me["password"],
        claims={"user_id": me["external_id"], "email": me["email"]},
    )

    assert provider(unique_user.repos.session, me["username"], "wrong").authenticate() is None


@pytest.mark.parametrize("status", [401, 403, 500])
def test_error_status_is_refused(monkeypatch: MonkeyPatch, unique_user: TestUser, status: int):
    me = new_identity()
    fake_endpoint(
        monkeypatch,
        username=me["username"],
        password=me["password"],
        claims={"user_id": me["external_id"], "email": me["email"]},
        status=status,
    )

    assert provider(unique_user.repos.session, me["username"], me["password"]).authenticate() is None


def test_unreachable_endpoint_is_refused(monkeypatch: MonkeyPatch, unique_user: TestUser):
    def timeout(*args, **kwargs):
        raise httpx.ConnectTimeout("too slow")

    monkeypatch.setattr(httpx, "post", timeout)
    assert provider(unique_user.repos.session, random_string(10), random_string(10)).authenticate() is None


def test_missing_id_claim_is_refused(monkeypatch: MonkeyPatch, unique_user: TestUser):
    me = new_identity()
    fake_endpoint(monkeypatch, username=me["username"], password=me["password"], claims={"email": me["email"]})

    assert provider(unique_user.repos.session, me["username"], me["password"]).authenticate() is None


def test_unreadable_token_is_refused(monkeypatch: MonkeyPatch, unique_user: TestUser):
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: httpx.Response(200, json={"jwt": {"token": "abc"}}))
    assert provider(unique_user.repos.session, random_string(10), random_string(10)).authenticate() is None


def test_empty_password_is_not_sent(monkeypatch: MonkeyPatch, unique_user: TestUser):
    endpoint = fake_endpoint(monkeypatch, username="someone", password="", claims={"user_id": 1})

    assert provider(unique_user.repos.session, "someone", "").authenticate() is None
    assert endpoint.calls == []


def test_locked_user_is_refused(monkeypatch: MonkeyPatch, unique_user: TestUser):
    me = new_identity()
    session = unique_user.repos.session
    fake_endpoint(
        monkeypatch,
        username=me["username"],
        password=me["password"],
        claims={"user_id": me["external_id"], "email": me["email"]},
    )
    assert provider(session, me["username"], me["password"]).authenticate() is not None

    repos = get_repositories(session, group_id=None, household_id=None)
    user = repos.users.get_one(str(me["external_id"]), "external_id")
    assert user is not None
    repos.users.patch(user.id, {"locked_at": datetime.now(UTC)})

    try:
        with pytest.raises(UserLockedOut):
            provider(session, me["username"], me["password"]).authenticate()
    finally:
        repos.users.patch(user.id, {"locked_at": None})  # other tests count the locked users


def test_no_password_reset_for_token_endpoint_user(monkeypatch: MonkeyPatch, unique_user: TestUser):
    me = new_identity()
    session = unique_user.repos.session
    fake_endpoint(
        monkeypatch,
        username=me["username"],
        password=me["password"],
        claims={"user_id": me["external_id"], "email": me["email"]},
    )
    assert provider(session, me["username"], me["password"]).authenticate() is not None

    assert PasswordResetService(session).generate_reset_token(me["email"]) is None


def test_does_not_claim_admin_account(monkeypatch: MonkeyPatch, unique_user_fn_scoped: TestUser):
    repos = get_repositories(unique_user_fn_scoped.repos.session, group_id=None, household_id=None)
    repos.users.patch(unique_user_fn_scoped.user_id, {"admin": True})
    me = new_identity()
    fake_endpoint(
        monkeypatch,
        username=me["username"],
        password=me["password"],
        claims={"user_id": me["external_id"], "email": unique_user_fn_scoped.email},
    )

    assert provider(unique_user_fn_scoped.repos.session, me["username"], me["password"]).authenticate() is None
    user = repos.users.get_one(unique_user_fn_scoped.user_id)
    assert user is not None
    assert user.auth_method == AuthMethod.MEALIE
