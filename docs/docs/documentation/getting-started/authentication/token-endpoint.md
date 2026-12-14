# Token Endpoint Authentication

Some services do not offer OIDC or LDAP, but do have an endpoint that takes a username and password and answers with a JWT. Mealie can log users in against such an endpoint. Users type their username and password for that service into Mealie's normal login form, and Mealie keeps its own session afterwards.

!!! warning "Mealie sees the passwords"
    With this login, the user's password for the outside service passes through Mealie in plain text. Only use it when you trust your Mealie server as much as the service itself. If the service offers OIDC, use [OpenID Connect](./oidc-v2.md) instead.

## How a login works

1. If the username or email belongs to a Mealie account, Mealie first checks the Mealie password. Local accounts, such as your admin, keep working when the outside service is down, and a correct Mealie password is never sent to the endpoint.
2. Otherwise Mealie posts `{"username": "...", "password": "..."}` as JSON to `TOKEN_ENDPOINT_URL`. HTTP 200 means the login worked; any other answer means it failed.
3. Mealie reads the JWT from the response at `TOKEN_ENDPOINT_TOKEN_FIELD` and takes the user's stable id from the `TOKEN_ENDPOINT_ID_CLAIM` claim. The JWT signature is not checked: the token comes straight from the endpoint over HTTPS, server to server.
4. The id is matched against users who logged in this way before. If there is no match, an existing Mealie account with the same email, made by hand, not yet linked and not an admin, is taken over. Otherwise a new user is created in the default group and household, if `TOKEN_ENDPOINT_SIGNUP_ENABLED` is on.
5. Name and email are copied from the endpoint on every login. Admin rights, group and household are set in Mealie and never changed by a login.

Mealie stores neither the JWT nor the password. Users who log in this way cannot change or reset their password in Mealie; `TOKEN_ENDPOINT_FORGOT_PASSWORD_URL` points the login page's reset link at the outside service instead.

!!! note "Email addresses"
    Taking over an existing account by email trusts the outside service to own its users' email addresses. Only enable this login for a service that does.

## Example

For an endpoint that answers like this:

```json
{
  "jwt": { "token": "<JWT with the claims user_id and email>" },
  "user": { "data": { "user_email": "anna@example.com", "display_name": "Anna" } }
}
```

```yaml
TOKEN_ENDPOINT_AUTH_ENABLED: "true"
TOKEN_ENDPOINT_URL: https://login.example.com/token
TOKEN_ENDPOINT_PROVIDER_NAME: Example
TOKEN_ENDPOINT_TOKEN_FIELD: jwt.token
TOKEN_ENDPOINT_ID_CLAIM: user_id
TOKEN_ENDPOINT_EMAIL_FIELDS: body.user.data.user_email,claim.email
TOKEN_ENDPOINT_NAME_FIELDS: body.user.data.display_name,claim.display_name
```

All settings are listed in the [backend configuration](../installation/backend-config.md#token-endpoint-auth).

Mealie locks an account after repeated failed logins, but only for accounts it knows. Limit login attempts per address in your reverse proxy as well, for example on `/api/auth/token`.
