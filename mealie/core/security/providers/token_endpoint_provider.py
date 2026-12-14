from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import httpx
import jwt
from sqlalchemy.exc import IntegrityError

from mealie.core import root_logger
from mealie.core.config import get_app_settings
from mealie.core.exceptions import UserLockedOut
from mealie.core.security.providers.credentials_provider import CredentialsProvider
from mealie.db.models.users.users import AuthMethod
from mealie.repos.all_repositories import AllRepositories, get_repositories
from mealie.schema.user.user import PrivateUser


class EmailTakenError(Exception):
    """The email of an outside user belongs to a Mealie account that must not be linked to them"""


@dataclass
class ExternalProfile:
    """The user as the token endpoint describes them"""

    external_id: str
    email: str | None
    full_name: str | None


def get_path(data: Any, path: str) -> Any:
    """Return the value at a dotted path such as jwt.token in nested dicts, or None if it is missing."""
    for key in path.split("."):
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def first_value(fields: str, body: Any, claims: dict) -> str | None:
    """
    Return the first non-empty text found in a list of places.

    Parameters
    ----------
    fields : str
        comma separated places, each claim.<name> for a JWT claim or body.<dotted path> for the response body
    body : Any
        the decoded JSON response of the token endpoint
    claims : dict
        the claims of the JWT

    """
    for field in fields.split(","):
        source, _, path = field.strip().partition(".")
        data = {"claim": claims, "body": body}.get(source)
        value = get_path(data, path)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


class TokenEndpointProvider(CredentialsProvider):
    """Authentication provider that checks a username and password against an outside token endpoint"""

    _logger = root_logger.get_logger("token_endpoint_provider")

    def authenticate(self) -> tuple[str, timedelta] | None:
        """Attempt to authenticate a user against the token endpoint, falling back to Mealie users"""
        # A local Mealie user is checked against the Mealie password first, so local admins keep working
        # while the outside service is down, and a correct local password never leaves Mealie. When that
        # fails, the endpoint is tried as well: this is how an account an admin made by hand is claimed on
        # its owner's first login. The cost is that a mistyped local password also goes to the endpoint.
        user = self.try_get_user(self.data.username)
        if user and user.auth_method == AuthMethod.MEALIE:
            token = super().authenticate()
            if token:
                return token
        elif user and user.auth_method != AuthMethod.TOKEN_ENDPOINT:
            return super().authenticate()  # refuses LDAP, OIDC and reverse proxy users, as without this provider

        profile = self.fetch_profile()
        if profile is None:
            return None

        repos = get_repositories(self.session, group_id=None, household_id=None)
        try:
            user = self.find_user(repos, profile)
        except EmailTakenError:
            return None

        if user is None:
            user = self.create_user(repos, profile)
            if user is None:
                return None
        elif user.is_locked:
            raise UserLockedOut()
        else:
            user = self.update_user(repos, user, profile)

        return self.get_access_token(user, self.data.remember_me)

    def fetch_profile(self) -> ExternalProfile | None:
        """Post the username and password to the token endpoint and read the user from its answer."""
        settings = get_app_settings()
        if not self.data.username or not self.data.password:
            return None

        try:
            response = httpx.post(
                settings.TOKEN_ENDPOINT_URL,  # type: ignore[arg-type]  # only set up when the URL is set
                json={"username": self.data.username, "password": self.data.password},
                timeout=settings.TOKEN_ENDPOINT_TIMEOUT,
            )
        except httpx.HTTPError as e:
            self._logger.error("[TokenEndpoint] Request failed: %s", e.__class__.__name__)
            return None

        if response.status_code != 200:
            self._logger.info("[TokenEndpoint] Login refused with HTTP %s", response.status_code)
            return None

        try:
            body = response.json()
            token = get_path(body, settings.TOKEN_ENDPOINT_TOKEN_FIELD)
            # The signature is not checked. That is safe only because the token comes straight from the
            # endpoint over https, server to server; never decode a token a browser hands in this way.
            claims = jwt.decode(token, options={"verify_signature": False})
        except ValueError, TypeError, jwt.InvalidTokenError:
            self._logger.error(
                "[TokenEndpoint] No readable JWT at '%s' in the response", settings.TOKEN_ENDPOINT_TOKEN_FIELD
            )
            return None

        external_id = claims.get(settings.TOKEN_ENDPOINT_ID_CLAIM)
        if external_id is None or str(external_id).strip() == "":
            self._logger.error("[TokenEndpoint] The JWT has no '%s' claim", settings.TOKEN_ENDPOINT_ID_CLAIM)
            return None

        return ExternalProfile(
            external_id=str(external_id).strip(),
            email=first_value(settings.TOKEN_ENDPOINT_EMAIL_FIELDS, body, claims),
            full_name=first_value(settings.TOKEN_ENDPOINT_NAME_FIELDS, body, claims),
        )

    def find_user(self, repos: AllRepositories, profile: ExternalProfile) -> PrivateUser | None:
        """Return the user linked to the external id, or claim a hand-made account with the same email."""
        user = repos.users.get_one(profile.external_id, "external_id")
        if user or not profile.email:
            return user

        user = repos.users.get_one(profile.email, "email", any_case=True)
        if user is None:
            return None

        # Only an account an admin made by hand, and not yet linked, is claimed. This trusts the outside
        # service to own its users' email addresses, so admin accounts are never claimed: anyone who
        # could register that email with the outside service would otherwise become a Mealie admin.
        if user.auth_method != AuthMethod.MEALIE or user.external_id or user.admin:
            self._logger.warning("[TokenEndpoint] The email belongs to another kind of account; not linking it")
            raise EmailTakenError()

        self._logger.info("[TokenEndpoint] Linking an existing Mealie account to the external id")
        return repos.users.patch(
            user.id,
            {
                "auth_method": AuthMethod.TOKEN_ENDPOINT,
                "external_id": profile.external_id,
                "login_attemps": 0,
                "locked_at": None,
            },
        )

    def create_user(self, repos: AllRepositories, profile: ExternalProfile) -> PrivateUser | None:
        """Create a Mealie user for a profile seen for the first time, if signup is enabled."""
        settings = get_app_settings()
        if not settings.TOKEN_ENDPOINT_SIGNUP_ENABLED:
            self._logger.info("[TokenEndpoint] No user found and signup is disabled")
            return None
        if not profile.email:
            self._logger.error(
                "[TokenEndpoint] Cannot create a user without an email; check TOKEN_ENDPOINT_EMAIL_FIELDS"
            )
            return None

        # the name the user logs in with, unless a different account already has it
        username = self.data.username
        if repos.users.get_one(username, "username", any_case=True):
            username = profile.email

        try:
            return repos.users.create(
                {
                    "username": username,
                    "password": "TokenEndpoint",  # never checked: credentials login refuses this auth method
                    "full_name": profile.full_name or username,
                    "email": profile.email,
                    "admin": False,
                    "auth_method": AuthMethod.TOKEN_ENDPOINT,
                    "external_id": profile.external_id,
                }
            )
        except Exception as e:
            self._logger.error("[TokenEndpoint] Could not create the user: %s", e)
            return None

    def update_user(self, repos: AllRepositories, user: PrivateUser, profile: ExternalProfile) -> PrivateUser:
        """Copy name and email from the profile, so they follow the outside service on every login."""
        changes: dict[str, str] = {}
        if profile.full_name and profile.full_name != user.full_name:
            changes["full_name"] = profile.full_name
        if profile.email and profile.email.lower() != (user.email or "").lower():
            changes["email"] = profile.email
        if not changes:
            return user

        try:
            return repos.users.patch(user.id, changes)
        except IntegrityError:
            self.session.rollback()
            self._logger.warning("[TokenEndpoint] The new email is taken by another account; keeping the old one")
            return user
