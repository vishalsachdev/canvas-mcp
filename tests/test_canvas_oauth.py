"""Tests for Canvas OAuth sign-in mode (hosted HTTP server).

Covers the Canvas token check, the sign-in request sent to Canvas, the
middleware that binds the signed-in user's Canvas token to a request, the
startup guards, and the whole path from a bearer token to a tool.
"""

import base64
import hashlib
import json
import re
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit

import fastmcp
import httpx
import httpx2
import pytest
from fastmcp import FastMCP
from fastmcp.server.auth import AccessToken, TokenVerificationError
from fastmcp.server.auth.oauth_proxy import upstream as upstream_module
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from starlette.testclient import TestClient

from canvas_mcp.core import config as config_module
from canvas_mcp.core.canvas_oauth import (
    CanvasOAuthProxy,
    CanvasTokenVerifier,
    build_canvas_oauth_provider,
    canvas_origin,
)
from canvas_mcp.core.credentials import get_request_credentials, is_http_request_active

API_URL = "https://canvas.example.edu/api/v1"
SCOPES = ["url:GET|/api/v1/users/:user_id/profile", "url:GET|/api/v1/courses"]

_OAUTH_ENV_NAMES = (
    "CANVAS_OAUTH_ENABLED",
    "CANVAS_OAUTH_CLIENT_ID",
    "CANVAS_OAUTH_CLIENT_SECRET",
    "CANVAS_OAUTH_SCOPES",
    "MCP_BASE_URL",
    "MCP_CANVAS_ALLOWED_USER_IDS",
    "MCP_CANVAS_ALLOW_ANY_USER",
    "CANVAS_API_TOKEN",
    "MCP_ACCESS_KEYS",
    "MCP_ALLOW_UNAUTHENTICATED",
    "ENTRA_AUTH_ENABLED",
    "MCP_ENTRA_ALLOWED_OIDS",
    "MCP_ENTRA_ALLOW_ANY_TENANT_IDENTITY",
    "ACCESS_REQUEST_ENABLED",
    "CANVAS_OAUTH_AUTHENTICATION_PROVIDER",
    "MCP_CANVAS_ALLOWED_LOGIN_IDS",
)


def _set_oauth_env(monkeypatch, tmp_path, **overrides):
    """A complete, valid Canvas OAuth configuration; None in overrides unsets."""
    for name in _OAUTH_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    env = {
        "CANVAS_API_URL": API_URL,
        "CANVAS_OAUTH_ENABLED": "true",
        "CANVAS_OAUTH_CLIENT_ID": "100000000000001",
        "CANVAS_OAUTH_CLIENT_SECRET": "test-client-secret-not-real",
        "CANVAS_OAUTH_SCOPES": " ".join(SCOPES),
        "MCP_BASE_URL": "http://localhost:8819",
        "MCP_CANVAS_ALLOWED_USER_IDS": "42",
    }
    env.update(overrides)
    for name, value in env.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    # OAuthProxy keeps its encrypted store under FASTMCP_HOME; keep tests out
    # of the developer's real one.
    monkeypatch.setattr(fastmcp.settings, "home", tmp_path)
    config_module.reset_config()
    return config_module.get_config()


# ---------------------------------------------------------------------------
# Config parsing
# ---------------------------------------------------------------------------


def test_scopes_split_on_whitespace_and_commas_and_dedupe(monkeypatch, tmp_path):
    config = _set_oauth_env(
        monkeypatch,
        tmp_path,
        CANVAS_OAUTH_SCOPES=f"{SCOPES[0]},\n{SCOPES[1]}  {SCOPES[0]}",
    )
    assert config.canvas_oauth_scopes == tuple(SCOPES)


def test_canvas_origin_drops_api_path():
    assert canvas_origin("https://canvas.example.edu/api/v1") == (
        "https://canvas.example.edu"
    )


# ---------------------------------------------------------------------------
# CanvasTokenVerifier: real httpx client, controlled transport
# ---------------------------------------------------------------------------


def _verifier(handler):
    return CanvasTokenVerifier(API_URL, transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_verifier_reads_own_profile_with_bearer_token():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(
            200,
            json={"id": 42, "name": "Pat Doe", "primary_email": "pat@example.edu"},
        )

    result = await _verifier(handler).verify_token("canvas-token")

    assert seen == {
        "url": f"{API_URL}/users/self/profile",
        "auth": "Bearer canvas-token",
    }
    assert result is not None
    assert result.token == "canvas-token"
    assert result.subject == "42"
    assert result.claims == {"canvas_user_id": "42"}
    # Name and email never leave the verifier.
    assert "Pat Doe" not in json.dumps(result.model_dump())
    assert "pat@example.edu" not in json.dumps(result.model_dump())


@pytest.mark.asyncio
async def test_verifier_keeps_only_the_canvas_user_id():
    # The profile's login_id is not the login the user signed in with, so it
    # must not reach the allowlist.
    def handler(request):
        return httpx.Response(
            200,
            json={
                "id": 42,
                "login_id": "jdoe",
                "name": "Pat Doe",
                "primary_email": "pat@example.edu",
            },
        )

    result = await _verifier(handler).verify_token("canvas-token")

    assert result is not None
    assert result.claims == {"canvas_user_id": "42"}
    assert "jdoe" not in json.dumps(result.model_dump())


@pytest.mark.asyncio
async def test_verifier_rejects_token_canvas_refuses():
    result = await _verifier(
        lambda request: httpx.Response(
            401, json={"errors": [{"message": "Invalid access token."}]}
        )
    ).verify_token("canvas-token")
    assert result is None


# Only Canvas refusing the token (401) makes it invalid. Any other answer means
# the check could not be made; calling the token invalid then would send the
# user through sign-in again for a Canvas hiccup.
@pytest.mark.asyncio
@pytest.mark.parametrize("status", [302, 403, 404, 429, 500, 503])
async def test_verifier_reports_unexpected_answers_as_unavailable(status):
    verifier = _verifier(lambda request: httpx.Response(status, json={"id": 42}))
    with pytest.raises(TokenVerificationError):
        await verifier.verify_token("canvas-token")


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [b"[]", b"{}", b"not json", b'{"id": null}'])
async def test_verifier_reports_profile_without_id_as_unavailable(body):
    verifier = _verifier(lambda request: httpx.Response(200, content=body))
    with pytest.raises(TokenVerificationError):
        await verifier.verify_token("canvas-token")


@pytest.mark.asyncio
async def test_verifier_reports_network_error_as_unavailable():
    def handler(request):
        raise httpx.ConnectError("unreachable", request=request)

    with pytest.raises(TokenVerificationError) as exc_info:
        await _verifier(handler).verify_token("canvas-token")
    assert "canvas-token" not in str(exc_info.value)


# ---------------------------------------------------------------------------
# The sign-in request sent to Canvas
# ---------------------------------------------------------------------------


def test_sign_in_goes_to_canvas_with_key_scopes_and_local_callback(monkeypatch, tmp_path):
    config = _set_oauth_env(monkeypatch, tmp_path)
    provider = build_canvas_oauth_provider(config)

    # A client asking for other scopes must not change what Canvas is asked for.
    url = provider._build_upstream_authorize_url(
        "txn-1", {"scopes": ["something-a-client-asked-for"]}
    )
    parts = urlsplit(url)
    query = parse_qs(parts.query)

    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == (
        "https://canvas.example.edu/login/oauth2/auth"
    )
    assert query["client_id"] == ["100000000000001"]
    assert query["redirect_uri"] == ["http://localhost:8819/auth/callback"]
    assert query["scope"] == [" ".join(SCOPES)]
    assert query["response_type"] == ["code"]
    assert "resource" not in query
    assert provider._upstream_token_endpoint == (
        "https://canvas.example.edu/login/oauth2/token"
    )
    assert provider._token_endpoint_auth_method == "client_secret_post"
    assert "authentication_provider" not in query


def test_sign_in_can_name_the_canvas_login_provider(monkeypatch, tmp_path):
    # Some schools put a discovery page in front of /login (one that can lead
    # to a different Canvas instance); naming the provider skips it.
    config = _set_oauth_env(
        monkeypatch, tmp_path, CANVAS_OAUTH_AUTHENTICATION_PROVIDER=" saml "
    )
    provider = build_canvas_oauth_provider(config)

    query = parse_qs(urlsplit(provider._build_upstream_authorize_url("txn-1", {})).query)

    assert query["authentication_provider"] == ["saml"]
    assert query["scope"] == [" ".join(SCOPES)]


# ---------------------------------------------------------------------------
# CanvasOAuthMiddleware
# ---------------------------------------------------------------------------


def _fake_config(allowed=frozenset({"42"}), allow_any=False):
    return SimpleNamespace(
        canvas_api_url=API_URL,
        mcp_canvas_allowed_user_ids=allowed,
        mcp_canvas_allow_any_user=allow_any,
    )


def _signed_in(canvas_user_id="42", token="canvas-token-42"):
    claims = {"canvas_user_id": canvas_user_id} if canvas_user_id else {}
    access_token = AccessToken(token=token, client_id="canvas", scopes=[], claims=claims)
    return {"type": "http", "headers": [], "user": AuthenticatedUser(access_token)}


async def _run_middleware(scope, config):
    from canvas_mcp.server import CanvasOAuthMiddleware

    seen = {}

    async def app(scope, receive, send):
        creds = get_request_credentials()
        seen["creds"] = creds
        seen["http_active"] = is_http_request_active()

    send = AsyncMock()
    with patch("canvas_mcp.server.get_config", return_value=config):
        await CanvasOAuthMiddleware(app)(scope, AsyncMock(), send)
    return seen, send


@pytest.mark.asyncio
async def test_middleware_binds_allowlisted_users_canvas_token():
    seen, send = await _run_middleware(_signed_in(), _fake_config())

    assert seen["creds"].api_token == "canvas-token-42"
    assert seen["creds"].api_url == API_URL
    send.assert_not_called()
    # Cleared once the request is over.
    assert get_request_credentials() is None
    assert is_http_request_active() is False


@pytest.mark.asyncio
async def test_middleware_refuses_user_not_on_allowlist():
    seen, send = await _run_middleware(_signed_in("7"), _fake_config())

    assert seen == {}
    assert send.call_args_list[0][0][0]["status"] == 403
    assert get_request_credentials() is None


@pytest.mark.asyncio
async def test_middleware_refuses_token_without_canvas_user_id():
    seen, send = await _run_middleware(
        _signed_in(canvas_user_id=None), _fake_config(allow_any=True, allowed=frozenset())
    )

    assert seen == {}
    assert send.call_args_list[0][0][0]["status"] == 403


@pytest.mark.asyncio
async def test_middleware_any_user_needs_empty_list_and_opt_in():
    seen, _ = await _run_middleware(
        _signed_in("7"), _fake_config(allowed=frozenset(), allow_any=True)
    )
    assert seen["creds"].api_token == "canvas-token-42"

    # A non-empty list still decides, even with the opt-in set.
    seen, send = await _run_middleware(
        _signed_in("7"), _fake_config(allowed=frozenset({"42"}), allow_any=True)
    )
    assert seen == {}
    assert send.call_args_list[0][0][0]["status"] == 403


@pytest.mark.asyncio
async def test_middleware_passes_unauthenticated_requests_without_credentials():
    seen, send = await _run_middleware({"type": "http", "headers": []}, _fake_config())

    # FastMCP's endpoint guard answers these with the 401 sign-in challenge;
    # a request that got further must still fail closed in the client.
    assert seen == {"creds": None, "http_active": True}
    send.assert_not_called()


# ---------------------------------------------------------------------------
# Startup guards
# ---------------------------------------------------------------------------


def _run_main(monkeypatch, tmp_path, transport="streamable-http", **overrides):
    _set_oauth_env(monkeypatch, tmp_path, **overrides)
    monkeypatch.setattr(
        "sys.argv", ["canvas-mcp-server", "--transport", transport, "--config"]
    )
    from canvas_mcp.server import main

    with pytest.raises(SystemExit) as exc_info:
        main()
    config_module.reset_config()
    return exc_info.value.code


def test_valid_oauth_config_starts_without_access_keys_or_opt_in(monkeypatch, tmp_path):
    assert _run_main(monkeypatch, tmp_path) == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"CANVAS_OAUTH_CLIENT_ID": None},
        {"CANVAS_OAUTH_CLIENT_SECRET": None},
        {"MCP_BASE_URL": None},
        {"MCP_BASE_URL": "http://mcp.example.edu"},
        {"MCP_BASE_URL": "https://"},
        {"MCP_CANVAS_ALLOWED_USER_IDS": None},
        {"MCP_CANVAS_ALLOWED_USER_IDS": None, "MCP_CANVAS_ALLOWED_LOGIN_IDS": "jdoe"},
        {"CANVAS_OAUTH_SCOPES": "url:GET|/api/v1/courses"},
        {"ENTRA_AUTH_ENABLED": "true", "MCP_ALLOW_UNAUTHENTICATED": "true"},
        {"MCP_ACCESS_KEYS": "key-abc"},
        {"ACCESS_REQUEST_ENABLED": "true"},
        {"CANVAS_API_TOKEN": "server-token"},
    ],
    ids=[
        "no-client-id",
        "no-client-secret",
        "no-base-url",
        "cleartext-public-base-url",
        "base-url-without-host",
        "empty-allowlist",
        "login-ids-only",
        "scopes-without-profile",
        "entra-too",
        "access-keys-too",
        "access-overlay-too",
        "server-token",
    ],
)
def test_bad_oauth_config_refuses_to_start(monkeypatch, tmp_path, overrides):
    assert _run_main(monkeypatch, tmp_path, **overrides) == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"MCP_BASE_URL": "https://mcp.example.edu"},
        {"MCP_BASE_URL": "http://127.0.0.1:8819"},
        {"MCP_CANVAS_ALLOWED_USER_IDS": None, "MCP_CANVAS_ALLOW_ANY_USER": "true"},
        {"CANVAS_OAUTH_SCOPES": None},
    ],
    ids=[
        "https-base-url",
        "loopback-base-url",
        "any-user-opt-in",
        "key-without-enforced-scopes",
    ],
)
def test_acceptable_oauth_variants_start(monkeypatch, tmp_path, overrides):
    assert _run_main(monkeypatch, tmp_path, **overrides) == 0
    # --config stops before the server is built: build it too, so a setting
    # that passes the checks but breaks the sign-in provider still fails here.
    _set_oauth_env(monkeypatch, tmp_path, **overrides)
    from canvas_mcp.server import create_server

    assert isinstance(create_server().auth, CanvasOAuthProxy)


def test_oauth_refused_on_stdio(monkeypatch, tmp_path):
    assert _run_main(monkeypatch, tmp_path, transport="stdio") == 1


# ---------------------------------------------------------------------------
# End to end: the real OAuthProxy sign-in, against a fake Canvas
# ---------------------------------------------------------------------------

_MCP_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}
_CALL_TOOL = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {"name": "current_canvas_token", "arguments": {}},
}
_CLIENT_REDIRECT = "http://localhost:9999/callback"


class FakeCanvas:
    """Canvas's token, revocation and profile endpoints.

    The authorization code ``code-<id>`` signs in Canvas user <id>, whose login
    ID is ``user<id>``. With ``acting_as_admin`` set, that admin is acting as
    the user, and Canvas names them in the token reply's ``real_user``.
    """

    def __init__(self, expires_in=3600):
        self.expires_in = expires_in
        self.acting_as_admin = None
        self.profiles = {}  # live access token -> profile
        self.profile_status = 200
        self.revoked = []
        self.refreshes = 0
        self.token_requests = []  # (form, Authorization header)

    def handle(self, request, response):
        path, method = request.url.path, request.method
        if path == "/login/oauth2/token" and method == "POST":
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            self.token_requests.append((form, request.headers.get("authorization")))
            if form["grant_type"] == "refresh_token":
                self.refreshes += 1
                user_id = form["refresh_token"].removeprefix("canvas-RT-")
                token = f"canvas-AT-{user_id}-refreshed-{self.refreshes}"
            else:
                user_id = form["code"].removeprefix("code-")
                token = f"canvas-AT-{user_id}"
            self.profiles[token] = {
                "id": int(user_id),
                "login_id": f"user{user_id}",
                "name": "Pat Doe",
            }
            body = {
                "access_token": token,
                "token_type": "Bearer",
                "user": {"id": int(user_id), "name": "Pat Doe"},
                "expires_in": self.expires_in,
            }
            if form["grant_type"] == "authorization_code":
                body["refresh_token"] = f"canvas-RT-{user_id}"
            if self.acting_as_admin is not None and form["grant_type"] == "authorization_code":
                body["real_user"] = {
                    "id": self.acting_as_admin,
                    "name": "Admin",
                    "global_id": str(self.acting_as_admin),
                }
            return response(200, json=body)
        if path == "/login/oauth2/token" and method == "DELETE":
            token = request.headers["authorization"].removeprefix("Bearer ")
            self.revoked.append(token)
            self.profiles.pop(token, None)
            return response(200, json={})
        if path == "/api/v1/users/self/profile":
            if self.profile_status != 200:
                return response(self.profile_status, text="unavailable")
            token = request.headers["authorization"].removeprefix("Bearer ")
            profile = self.profiles.get(token)
            if profile is None:
                return response(401, json={"errors": [{"message": "Invalid access token."}]})
            return response(200, json=profile)
        return response(404)


def _signed_in_app(monkeypatch, tmp_path, canvas, **env):
    """The HTTP app in Canvas OAuth mode, with every Canvas call going to ``canvas``."""
    config = _set_oauth_env(monkeypatch, tmp_path, **env)

    # OAuthProxy's token client (code exchange and refresh) uses httpx2.
    def token_client(timeout=None):
        return httpx2.AsyncClient(
            timeout=timeout,
            transport=httpx2.MockTransport(lambda r: canvas.handle(r, httpx2.Response)),
        )

    monkeypatch.setattr(
        upstream_module, "httpx2", SimpleNamespace(AsyncClient=token_client)
    )
    provider = build_canvas_oauth_provider(
        config,
        transport=httpx.MockTransport(lambda r: canvas.handle(r, httpx.Response)),
    )
    mcp = FastMCP("canvas-oauth-test", auth=provider)

    @mcp.tool
    async def current_canvas_token() -> str:
        creds = get_request_credentials()
        return creds.api_token if creds else "no-credentials"

    from canvas_mcp.server import build_http_app

    return config, build_http_app(mcp)


def _client(app):
    return TestClient(
        app,
        base_url="http://localhost:8819",
        follow_redirects=False,
        raise_server_exceptions=False,
    )


def _sign_in(client, canvas_user_id):
    """Sign in the way an MCP client and its user's browser do.

    Returns the response to Canvas's redirect back to this server, and the
    MCP client's bearer token when sign-in succeeded (else None).
    """
    registration = client.post(
        "/register",
        json={
            "redirect_uris": [_CLIENT_REDIRECT],
            "client_name": "test client",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        },
    )
    client_id = registration.json()["client_id"]
    verifier = "v" * 60
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    authorize = client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": _CLIENT_REDIRECT,
            "state": "client-state",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
    )
    txn_id = parse_qs(urlsplit(authorize.headers["location"]).query)["txn_id"][0]
    consent = client.get("/consent", params={"txn_id": txn_id})
    csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', consent.text).group(1)
    approved = client.post(
        "/consent", data={"txn_id": txn_id, "action": "approve", "csrf_token": csrf}
    )
    assert urlsplit(approved.headers["location"]).path == "/login/oauth2/auth"

    callback = client.get(
        "/auth/callback", params={"code": f"code-{canvas_user_id}", "state": txn_id}
    )
    if callback.status_code != 302:
        return callback, None
    code = parse_qs(urlsplit(callback.headers["location"]).query)["code"][0]
    token = client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
            "client_id": client_id,
            "redirect_uri": _CLIENT_REDIRECT,
        },
    )
    assert token.status_code == 200, token.text
    return callback, token.json()["access_token"]


def _call_tool(client, bearer):
    return client.post(
        "/mcp",
        headers={**_MCP_HEADERS, "Authorization": f"Bearer {bearer}"},
        json=_CALL_TOOL,
    )


def test_allowlisted_users_canvas_token_reaches_tools(monkeypatch, tmp_path):
    canvas = FakeCanvas()
    _, app = _signed_in_app(monkeypatch, tmp_path, canvas)

    with _client(app) as client:
        callback, bearer = _sign_in(client, 42)
        allowed = _call_tool(client, bearer)
        anonymous = client.post("/mcp", headers=_MCP_HEADERS, json=_CALL_TOOL)
        forged = _call_tool(client, "forged")
        metadata = client.get("/.well-known/oauth-authorization-server")

    assert callback.status_code == 302
    assert allowed.status_code == 200
    assert "canvas-AT-42" in allowed.text
    # The MCP client never holds the Canvas token itself.
    assert "canvas-AT-42" not in bearer
    assert anonymous.status_code == 401
    assert "resource_metadata" in anonymous.headers.get("www-authenticate", "")
    assert forged.status_code == 401
    assert metadata.json()["authorization_endpoint"] == "http://localhost:8819/authorize"
    assert canvas.revoked == []
    # Canvas documents the client ID and secret as form fields, and the code
    # exchange must name the callback Canvas sent the browser to.
    [(form, authorization)] = canvas.token_requests
    assert authorization is None
    assert form["grant_type"] == "authorization_code"
    assert form["client_id"] == "100000000000001"
    assert form["client_secret"] == "test-client-secret-not-real"
    assert form["redirect_uri"] == "http://localhost:8819/auth/callback"
    assert form["code_verifier"]


def test_sign_in_refuses_and_revokes_user_not_on_allowlist(monkeypatch, tmp_path):
    canvas = FakeCanvas()
    _, app = _signed_in_app(monkeypatch, tmp_path, canvas)

    with _client(app) as client:
        callback, bearer = _sign_in(client, 7)

    # No code goes back to the MCP client, so no Canvas token is ever stored
    # for it; Canvas is told to delete the token it issued.
    assert bearer is None
    assert "location" not in callback.headers
    assert "not allowed to use this MCP server" in callback.text
    assert "canvas-AT-7" not in callback.text
    assert canvas.revoked == ["canvas-AT-7"]


def test_login_id_does_not_admit_a_user(monkeypatch, tmp_path):
    # Canvas login IDs are unique only per login provider, and the profile's
    # login_id need not be the login used, so only user IDs are matched.
    canvas = FakeCanvas()
    _, app = _signed_in_app(
        monkeypatch, tmp_path, canvas, MCP_CANVAS_ALLOWED_LOGIN_IDS="user7"
    )

    with _client(app) as client:
        callback, bearer = _sign_in(client, 7)

    assert bearer is None
    assert canvas.revoked == ["canvas-AT-7"]


def test_sign_in_refuses_admin_acting_as_a_listed_user(monkeypatch, tmp_path):
    canvas = FakeCanvas()
    canvas.acting_as_admin = 9
    _, app = _signed_in_app(monkeypatch, tmp_path, canvas)

    with _client(app) as client:
        callback, bearer = _sign_in(client, 42)

    assert bearer is None
    assert "location" not in callback.headers
    assert "acting as another Canvas user" in callback.text
    assert "canvas-AT-42" not in callback.text
    assert canvas.revoked == ["canvas-AT-42"]


def test_sign_in_refused_when_canvas_cannot_confirm_the_user(monkeypatch, tmp_path):
    canvas = FakeCanvas()
    canvas.profile_status = 503
    _, app = _signed_in_app(monkeypatch, tmp_path, canvas)

    with _client(app) as client:
        callback, bearer = _sign_in(client, 42)

    assert bearer is None
    assert "location" not in callback.headers
    assert canvas.revoked == ["canvas-AT-42"]


def test_user_taken_off_allowlist_is_refused_on_next_request(monkeypatch, tmp_path):
    canvas = FakeCanvas()
    config, app = _signed_in_app(monkeypatch, tmp_path, canvas)

    with _client(app) as client:
        _, bearer = _sign_in(client, 42)
        monkeypatch.setattr(config, "mcp_canvas_allowed_user_ids", frozenset({"7"}))
        refused = _call_tool(client, bearer)

    assert refused.status_code == 403
    assert "canvas-AT" not in refused.text


def test_canvas_outage_does_not_sign_the_user_out(monkeypatch, tmp_path):
    canvas = FakeCanvas()
    _, app = _signed_in_app(monkeypatch, tmp_path, canvas)

    with _client(app) as client:
        _, bearer = _sign_in(client, 42)
        canvas.profile_status = 503
        during = _call_tool(client, bearer)
        canvas.profile_status = 200
        after = _call_tool(client, bearer)

    # A 401 would tell the MCP client its sign-in is gone.
    assert during.status_code != 401
    assert "invalid_token" not in during.headers.get("www-authenticate", "")
    assert after.status_code == 200
    assert "canvas-AT-42" in after.text


def test_canvas_token_refreshed_before_it_runs_out(monkeypatch, tmp_path):
    # A Canvas token checked at the start of a request must not expire while
    # the tools are still using it, so one near expiry is refreshed first.
    canvas = FakeCanvas(expires_in=60)
    _, app = _signed_in_app(monkeypatch, tmp_path, canvas)

    with _client(app) as client:
        _, bearer = _sign_in(client, 42)
        response = _call_tool(client, bearer)

    assert canvas.refreshes == 1
    assert "canvas-AT-42-refreshed-1" in response.text
