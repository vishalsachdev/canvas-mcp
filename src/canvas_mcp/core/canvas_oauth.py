"""Canvas OAuth sign-in for the hosted HTTP server.

Canvas has no dynamic client registration, so FastMCP's OAuthProxy stands in
front of it: MCP clients register with this server, users sign in through
Canvas with an admin-issued developer key, and the proxy keeps each user's
Canvas tokens (encrypted, under ``FASTMCP_HOME``) and refreshes them. Each
request then reaches the tools carrying that user's own Canvas access token.

The allowlist of Canvas user IDs is applied twice: at sign-in, before the
proxy keeps anything (a refused user's Canvas token is revoked), and on every
request, so a user taken off the list is refused from their next request.
"""

from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastmcp.server.auth import (
    AccessToken,
    OAuthProxy,
    TokenVerificationError,
    TokenVerifier,
)
from fastmcp.server.auth.oauth_proxy.upstream import AsyncOAuth2Client

from .config import Config
from .logging import log_warning

# The server reads each user's profile to learn who signed in, so a developer
# key with Enforce Scopes must allow this route.
PROFILE_SCOPE = "url:GET|/api/v1/users/:user_id/profile"

# Canvas access tokens last an hour. The token FastMCP hands to MCP clients
# only points at the stored Canvas token, which is checked (and refreshed when
# it has expired) on every request, so it can safely outlive it. A workday
# lifetime spares clients that refresh poorly (mcp-remote) a full sign-in
# after every idle hour.
CLIENT_TOKEN_LIFETIME_SECONDS = 8 * 60 * 60

# Refresh a Canvas token this long before it expires, so a token checked at
# the start of a request does not run out while the tools are using it.
CANVAS_TOKEN_REFRESH_MARGIN_SECONDS = 120


def canvas_origin(api_url: str) -> str:
    """Return the scheme and host of a Canvas API URL (OAuth lives at the root)."""
    parts = urlsplit(api_url)
    return f"{parts.scheme}://{parts.netloc}"


def canvas_user_allowed(config: Any, canvas_user_id: str) -> bool:
    """Whether MCP_CANVAS_ALLOWED_USER_IDS admits this Canvas user.

    With the list empty, everyone is admitted only if
    MCP_CANVAS_ALLOW_ANY_USER=true.
    """
    if not canvas_user_id:
        return False
    if canvas_user_id in config.mcp_canvas_allowed_user_ids:
        return True
    return bool(
        not config.mcp_canvas_allowed_user_ids and config.mcp_canvas_allow_any_user
    )


async def revoke_canvas_token(
    api_url: str,
    token: str,
    timeout: float = 10.0,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    """Ask Canvas to delete an access token and its refresh token (best effort)."""
    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
            response = await client.delete(
                f"{canvas_origin(api_url)}/login/oauth2/token",
                headers={"Authorization": f"Bearer {token}"},
            )
    except httpx.HTTPError as exc:
        log_warning("Could not revoke a Canvas token", error=type(exc).__name__)
        return
    if response.status_code != 200:
        log_warning("Could not revoke a Canvas token", status=response.status_code)


class CanvasTokenVerifier(TokenVerifier):
    """Check a Canvas access token by reading the caller's own profile.

    Canvas tokens are opaque and Canvas offers no introspection endpoint, so
    the check is a real API call. It reads /users/self/profile because a scoped
    developer key may allow only that identity route. Only a 401 from Canvas
    makes the token invalid (and lets OAuthProxy try a refresh); any other
    failure raises TokenVerificationError, so a Canvas outage does not send
    users through sign-in again.
    """

    def __init__(
        self,
        api_url: str,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__()
        self._profile_url = f"{api_url.rstrip('/')}/users/self/profile"
        self._timeout = timeout
        self._transport = transport

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.get(
                    self._profile_url, headers={"Authorization": f"Bearer {token}"}
                )
        except httpx.HTTPError as exc:
            raise _check_unavailable(type(exc).__name__) from exc

        if response.status_code == 401:
            return None
        if response.status_code != 200:
            raise _check_unavailable(f"HTTP {response.status_code}")
        try:
            profile = response.json()
        except ValueError:
            profile = None
        user_id = profile.get("id") if isinstance(profile, dict) else None
        if user_id is None:
            raise _check_unavailable("profile without a user ID")

        # Keep only the user ID the allowlist matches: the profile also carries
        # the user's name, email and a login ID, which have no use here.
        return AccessToken(
            token=token,
            client_id="canvas",
            scopes=[],
            subject=str(user_id),
            claims={"canvas_user_id": str(user_id)},
        )


def _check_unavailable(reason: str) -> TokenVerificationError:
    log_warning("Canvas token check failed", error=reason)
    return TokenVerificationError(f"Canvas token check failed: {reason}")


class SignInRefused(Exception):
    """A Canvas sign-in this server will not accept; the message is shown to the user."""


class _CanvasTokenClient(AsyncOAuth2Client):
    """OAuthProxy's Canvas token client, checking each new sign-in.

    ``fetch_token`` exchanges the code Canvas returns after sign-in (refreshes
    use ``refresh_token``). The check runs before OAuthProxy keeps the tokens:
    if it raises, OAuthProxy shows the user an error and stores nothing.
    """

    def __init__(
        self, admit: Callable[[dict[str, Any]], Awaitable[None]], **kwargs: Any
    ) -> None:
        super().__init__(**kwargs)
        self._admit = admit

    async def fetch_token(
        self, url: str, *, grant_type: str = "authorization_code", **params: Any
    ) -> dict[str, Any]:
        tokens = await super().fetch_token(url, grant_type=grant_type, **params)
        if grant_type == "authorization_code":
            await self._admit(tokens)
        return tokens


class CanvasOAuthProxy(OAuthProxy):
    """OAuthProxy that refuses Canvas users the allowlist does not admit.

    The check runs at sign-in, when the code Canvas returns is exchanged for
    tokens. A refused user's Canvas token is revoked and never stored.
    """

    def __init__(
        self,
        config: Config,
        transport: httpx.AsyncBaseTransport | None = None,
        **kwargs: Any,
    ) -> None:
        self._canvas_config = config
        self._canvas_transport = transport
        self._canvas_verifier = CanvasTokenVerifier(
            config.canvas_api_url, timeout=config.api_timeout, transport=transport
        )
        super().__init__(token_verifier=self._canvas_verifier, **kwargs)

    def _create_upstream_oauth_client(self) -> AsyncOAuth2Client:
        config = self._canvas_config
        return _CanvasTokenClient(
            admit=self._admit_sign_in,
            client_id=config.canvas_oauth_client_id,
            client_secret=config.canvas_oauth_client_secret,
            # Canvas documents the client ID and secret as form fields.
            token_endpoint_auth_method="client_secret_post",
            timeout=config.api_timeout,
        )

    async def _admit_sign_in(self, tokens: dict[str, Any]) -> None:
        access_token = tokens.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise SignInRefused("Canvas sent no access token. Please try again.")
        # An admin acting as a user in Canvas gets a token for that user, and
        # Canvas names the admin in real_user. Refuse it: the allowlist would
        # otherwise admit the admin as the user.
        real_user = tokens.get("real_user")
        if real_user:
            user = tokens.get("user")
            log_warning(
                "Canvas sign-in refused: acting as another user",
                canvas_user_id=str(user.get("id", "")) if isinstance(user, dict) else "",
                real_canvas_user_id=(
                    str(real_user.get("id", "")) if isinstance(real_user, dict) else ""
                ),
            )
            await self._revoke(access_token)
            raise SignInRefused(
                "Signing in while acting as another Canvas user is not allowed. "
                "Stop acting as them in Canvas, then sign in again."
            )
        try:
            checked = await self._canvas_verifier.verify_token(access_token)
        except TokenVerificationError:
            await self._revoke(access_token)
            raise SignInRefused(
                "Canvas could not confirm who signed in. Please try again shortly."
            ) from None
        claims = checked.claims if checked is not None else {}
        canvas_user_id = str(claims.get("canvas_user_id") or "")
        if not canvas_user_allowed(self._canvas_config, canvas_user_id):
            log_warning(
                "Canvas sign-in refused: not on the allowlist",
                canvas_user_id=canvas_user_id,
            )
            await self._revoke(access_token)
            raise SignInRefused(
                "This Canvas account is not allowed to use this MCP server."
            )

    async def _revoke(self, access_token: str) -> None:
        config = self._canvas_config
        await revoke_canvas_token(
            config.canvas_api_url,
            access_token,
            timeout=config.api_timeout,
            transport=self._canvas_transport,
        )


def build_canvas_oauth_provider(
    config: Config, transport: httpx.AsyncBaseTransport | None = None
) -> CanvasOAuthProxy:
    """Build the OAuthProxy that signs users in through Canvas.

    ``transport`` carries the server's own Canvas calls (profile checks and
    revocation); tests pass a mock one.
    """
    origin = canvas_origin(config.canvas_api_url)
    # Always ask Canvas for exactly the developer key's scopes, whatever an MCP
    # client requests: these parameters are applied last, and Canvas refuses a
    # sign-in that asks for scopes the key does not have.
    authorize_params: dict[str, str] = {}
    if config.canvas_oauth_scopes:
        authorize_params["scope"] = " ".join(config.canvas_oauth_scopes)
    # Canvas passes this on to /login, which then goes straight to that login
    # provider instead of a discovery page.
    if config.canvas_oauth_authentication_provider:
        authorize_params["authentication_provider"] = (
            config.canvas_oauth_authentication_provider
        )
    return CanvasOAuthProxy(
        config,
        transport=transport,
        upstream_authorization_endpoint=f"{origin}/login/oauth2/auth",
        upstream_token_endpoint=f"{origin}/login/oauth2/token",
        upstream_client_id=config.canvas_oauth_client_id,
        upstream_client_secret=config.canvas_oauth_client_secret,
        base_url=config.mcp_base_url,
        # Canvas documents the client ID and secret as form fields.
        token_endpoint_auth_method="client_secret_post",
        # Canvas ignores RFC 8707 resource indicators.
        forward_resource=False,
        extra_authorize_params=authorize_params or None,
        fastmcp_access_token_expiry_seconds=CLIENT_TOKEN_LIFETIME_SECONDS,
        token_expiry_threshold_seconds=CANVAS_TOKEN_REFRESH_MARGIN_SECONDS,
    )
