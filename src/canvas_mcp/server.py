#!/usr/bin/env python3
"""
Canvas MCP Server

A Model Context Protocol server for Canvas LMS integration.
Provides educators and students with AI-powered tools for course management,
assignment handling, discussion facilitation, student analytics, and personal
academic tracking.

Supports two transport modes:
- stdio (default): Local process communication, credentials from .env
- streamable-http: HTTP server, per-request token via X-Canvas-Token header;
  the Canvas API URL is pinned by server config (CANVAS_API_URL), not the client.
"""

import argparse
import asyncio
import base64
import hmac
import json
import sys
import time
import uuid
from typing import Any

from fastmcp import FastMCP

from .core.config import get_config, validate_canvas_url_scheme, validate_config
from .core.credentials import (
    RequestCredentials,
    clear_http_request_context,
    set_http_request_active,
    set_request_credentials,
)
from .core.logging import log_error, log_info, log_warning
from .core.tool_policy import (
    ToolPolicyError,
    apply_tool_policy,
    policy_notice,
    resolve_tool_policy,
)
from .core.tool_results import install_tool_result_contract
from .resources import register_resources_and_prompts
from .tools import (
    register_accessibility_tools,
    register_admin_tools,
    register_code_execution_tools,
    register_content_migration_tools,
    register_course_tools,
    register_discovery_tools,
    register_educator_assignment_tools,
    register_educator_course_tools,
    register_educator_discussion_tools,
    register_educator_file_tools,
    register_educator_messaging_tools,
    register_educator_module_tools,
    register_educator_page_crud_tools,
    register_enrollment_tools,
    register_group_creation_tools,
    register_media_gallery_tools,
    register_page_tools,
    register_peer_review_comment_tools,
    register_peer_review_tools,
    register_rubric_tools,
    register_self_identity_tools,
    register_shared_assignment_tools,
    register_shared_content_tools,
    register_shared_discussion_tools,
    register_shared_file_tools,
    register_shared_messaging_tools,
    register_shared_module_tools,
    register_student_calendar_tools,
    register_student_feed_tools,
    register_student_grade_tools,
    register_student_group_tools,
    register_student_messaging_tools,
    register_student_planner_tools,
    register_student_quiz_tools,
    register_student_tools,
    register_student_write_tools,
)


async def _send_json_error(send: Any, status: int, message: str) -> None:
    """Emit a minimal ASGI JSON error response (used to fail closed)."""
    body = json.dumps({"error": message}).encode("utf-8")
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
        ],
    })
    await send({"type": "http.response.body", "body": body})


# The only public (pre-auth) route posts a form containing one short signed
# token. 8 KiB is far more than that and far less than a useful memory-pressure
# lever for an unauthenticated caller.
_MAX_PUBLIC_BODY_BYTES = 8 * 1024


def _declared_content_length(headers: Any) -> int | None:
    """Parse Content-Length from raw ASGI headers, or None if absent/unparseable."""
    for name, value in headers or []:
        if name.lower() == b"content-length":
            try:
                return int(value)
            except (TypeError, ValueError):
                return None
    return None


async def _read_body(receive: Any, max_bytes: int | None = None) -> bytes | None:
    """Read an ASGI request body, optionally refusing bodies over ``max_bytes``.

    Returns ``None`` when the cap is exceeded. The check runs per chunk rather
    than on the assembled body, so an oversized or chunked upload is abandoned
    while it streams instead of being buffered first — and because the caller on
    the public route is unauthenticated, the accumulated bytes are dropped rather
    than kept for a request that will be rejected anyway.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        msg = await receive()
        chunk = msg.get("body", b"")
        if max_bytes is not None:
            total += len(chunk)
            if total > max_bytes:
                return None
        chunks.append(chunk)
        if not msg.get("more_body", False):
            break
    return b"".join(chunks)


def _access_key_ok(presented: str, allowed: frozenset[str]) -> bool:
    """Constant-time check of a presented access key against the allowed set."""
    if not presented:
        return False
    # compare_digest against each key; the any() still runs every comparison's
    # constant-time op, avoiding early-exit timing leaks on the matched key.
    return any(hmac.compare_digest(presented, key) for key in allowed)


def _client_principal_id(headers: dict[bytes, bytes]) -> str | None:
    """Read the Entra object id from Azure App Service's injected identity header.

    ``X-MS-CLIENT-PRINCIPAL-ID`` is set by the App Service auth layer *after* it
    validates the token; external callers cannot spoof it (the platform strips
    inbound ``X-MS-*`` headers). Empty/absent → ``None``.
    """
    pid = headers.get(b"x-ms-client-principal-id", b"").decode("utf-8", errors="ignore").strip()
    return pid or None


def _client_principal_claims(headers: dict[bytes, bytes]) -> dict[str, str]:
    """Decode the base64 JSON ``X-MS-CLIENT-PRINCIPAL`` header into a claim map.

    The header is ``{"claims": [{"typ": ..., "val": ...}, ...]}``. Returns an
    empty dict on any parse failure (used only for audit context, never auth).
    """
    raw = headers.get(b"x-ms-client-principal", b"")
    if not raw:
        return {}
    try:
        payload = json.loads(base64.b64decode(raw))
        return {
            c["typ"]: c["val"]
            for c in payload.get("claims", [])
            if "typ" in c and "val" in c
        }
    except Exception:
        return {}


_ADMIN_APPROVE_PATH = "/admin/access/approve"
_ADMIN_CONFIRM_PATH = "/admin/access/confirm"


_overlay_store = None


def _access_store(config: Any) -> Any:
    """Build the overlay store once and reuse it across requests.

    The store's ``is_granted`` TTL cache is per-instance, so it only works if
    the instance survives between requests — rebuilding per request also re-ran
    ``create_table_if_not_exists`` and a fresh credential/client every time.
    Returns None until it can be built (feature off / azure unavailable), and
    retries on the next call so a transient build failure self-heals.
    """
    global _overlay_store
    if _overlay_store is None:
        from .core.access.factory import build_store
        _overlay_store = build_store(config)
    return _overlay_store


def reset_overlay_store() -> None:
    """Discard the memoized overlay store (test isolation; mirrors reset_config)."""
    global _overlay_store
    _overlay_store = None


# Admission control for the denied-identity notification path. The email
# cooldown lives in the storage backend, which is only consulted *inside* the
# scheduled task — so without a gate here, every denied request already cost an
# Azure client construction, an asyncio task, and a backend round-trip before
# anything decided not to send. A denied caller can repeat at will (the 403 is
# returned immediately), so that work is attacker-controlled.
_NOTIFY_MIN_INTERVAL_SECONDS = 300
_NOTIFY_MAX_INFLIGHT = 8
_NOTIFY_MAX_TRACKED_OIDS = 1024

_notify_last_scheduled: dict[str, float] = {}
_notify_inflight: set[Any] = set()
_email_sender = None


def reset_notify_state() -> None:
    """Clear notification admission state (test isolation)."""
    global _email_sender
    _notify_last_scheduled.clear()
    _notify_inflight.clear()
    _email_sender = None


def _notify_admitted(oid: str, now: float) -> bool:
    """Decide whether to do any notification work for ``oid``, cheaply."""
    if len(_notify_inflight) >= _NOTIFY_MAX_INFLIGHT:
        return False

    last = _notify_last_scheduled.get(oid)
    if last is not None and (now - last) < _NOTIFY_MIN_INTERVAL_SECONDS:
        return False

    # Bound the table itself: it is keyed by attacker-supplied identities, so an
    # unbounded dict is the same leak one layer up. Oldest entries go first.
    if len(_notify_last_scheduled) >= _NOTIFY_MAX_TRACKED_OIDS:
        for stale, _ in sorted(_notify_last_scheduled.items(), key=lambda kv: kv[1])[:64]:
            _notify_last_scheduled.pop(stale, None)

    _notify_last_scheduled[oid] = now
    return True


def _schedule_notify(config: Any, store: Any, requester: Any) -> None:
    """Fire-and-forget admin email; never blocks or breaks the request path."""
    global _email_sender
    from .core.access.factory import build_email_sender
    from .core.access.notify import notify_access_request

    now_float = time.time()
    if not _notify_admitted(getattr(requester, "oid", ""), now_float):
        return

    # Memoized: this builds an Azure credential and client, which is far too
    # much work to repeat per denied request.
    if _email_sender is None:
        _email_sender = build_email_sender(config)
    sender = _email_sender
    if sender is None:
        return
    now = int(time.time())
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
    task = asyncio.create_task(notify_access_request(
        store=store, requester=requester, secret=config.access_token_secret,
        approve_base_url=config.access_approve_base_url,
        admin_emails=config.access_admin_emails,
        cooldown_hours=config.access_notify_cooldown_hours,
        ttl_seconds=24 * 3600, send_email=sender,
        jti=uuid.uuid4().hex, now=now, now_iso=now_iso))
    # Tracked so the in-flight cap above is real, and so the task is not garbage
    # collected mid-flight (asyncio only holds a weak reference).
    _notify_inflight.add(task)
    task.add_done_callback(_notify_inflight.discard)


class CanvasCredentialMiddleware:
    """ASGI middleware that extracts the caller's Canvas token from headers.

    For each incoming HTTP request, reads X-Canvas-Token and combines it with
    the server-pinned CANVAS_API_URL so make_canvas_request uses the caller's
    own Canvas token instead of any server .env token.

    Fail-closed semantics:
    - When MCP_ACCESS_KEYS is configured, a missing/invalid X-MCP-Access-Key
      returns HTTP 401 before anything else (the v1 multi-user gate).
    - A missing/blank X-Canvas-Token returns HTTP 401 before the app runs.
    - X-Canvas-URL is ignored (logged); the Canvas API URL is never
      client-controlled, which removes the SSRF surface entirely.
    - The "HTTP request active" marker is set so downstream code refuses to
      fall back to the server's own credentials.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            # Passthrough for lifespan and other non-HTTP scopes
            await self.app(scope, receive, send)
            return

        config = get_config()
        path = scope.get("path", "")

        # --- Admin access-approval routes (intercepted before any token gate) ---
        if path in (_ADMIN_APPROVE_PATH, _ADMIN_CONFIRM_PATH):
            from .core.access.factory import feature_ready
            if not (config.access_request_enabled and feature_ready(config)):
                await _send_json_error(send, 404, "Not found")
                return
            store = _access_store(config)
            if store is None:
                await _send_json_error(send, 503, "Access service unavailable")
                return
            from .core.access import routes
            now = int(time.time())
            if path == _ADMIN_APPROVE_PATH:
                await routes.handle_approve(scope.get("query_string", b""), send,
                                            store=store, secret=config.access_token_secret, now=now)
            else:
                # This route is reached before any authentication, so bound it
                # before reading anything. It only ever carries a short signed
                # token in a form post.
                if scope.get("method", "").upper() != "POST":
                    await _send_json_error(send, 405, "Method not allowed")
                    return
                declared = _declared_content_length(scope.get("headers", []))
                if declared is not None and declared > _MAX_PUBLIC_BODY_BYTES:
                    await _send_json_error(send, 413, "Request body too large")
                    return
                body = await _read_body(receive, max_bytes=_MAX_PUBLIC_BODY_BYTES)
                if body is None:
                    await _send_json_error(send, 413, "Request body too large")
                    return
                await routes.handle_confirm(body, send, store=store,
                                            secret=config.access_token_secret, now=now)
            return

        set_http_request_active(True)
        try:
            # Parse headers from ASGI scope (list of [name, value] byte pairs)
            headers = dict(scope.get("headers", []))

            if config.entra_auth_enabled:
                # Entra platform-auth path: Azure App Service has already validated
                # the bearer token and (for unauthenticated callers) emitted the
                # 401 + RFC 9728 challenge before we ran. Here we enforce the
                # per-identity allowlist + audit on the trusted injected header.
                # Student records are FERPA "Sensitive" — fail closed if the
                # platform identity is absent (defense-in-depth) or not allowlisted.
                oid = _client_principal_id(headers)
                if not oid:
                    await _send_json_error(send, 401, "Missing verified Entra identity")
                    return
                # An empty env allowlist admits every tenant identity ONLY under
                # the explicit opt-in; otherwise it admits no one by itself, so
                # with the overlay on it means "overlay grants only".
                any_identity = (
                    not config.mcp_entra_allowed_oids
                    and config.mcp_entra_allow_any_tenant_identity
                )
                in_env = oid in config.mcp_entra_allowed_oids
                in_overlay = False
                store = None
                if not (in_env or any_identity) and config.access_request_enabled:
                    store = _access_store(config)
                    in_overlay = store.is_granted(oid) if store else False
                if not (any_identity or in_env or in_overlay):
                    # Send the deny FIRST, so scheduling the access-request email
                    # can never delay or break the 403 (auth boundary: respond,
                    # then notify). The notify is additionally guarded so a
                    # scheduling error degrades to "no email", never a dropped 403.
                    await _send_json_error(send, 403, "Identity not authorized for this MCP server")
                    if config.access_request_enabled and store is not None:
                        try:
                            claims_for_req = _client_principal_claims(headers)
                            from .core.access.store import Requester
                            requester = Requester(
                                oid=oid,
                                upn=claims_for_req.get("preferred_username")
                                or claims_for_req.get("upn", ""),
                                display_name=claims_for_req.get("name", ""))
                            _schedule_notify(config, store, requester)
                        except Exception as exc:
                            log_error(f"access-request notify scheduling failed: {exc}")
                    return
                claims = _client_principal_claims(headers)
                # Log only the stable, opaque identifiers (oid GUID, scope, client
                # app id) — NOT X-MS-CLIENT-PRINCIPAL-NAME, which is the user's
                # UPN/email and would write PII to the app log on every request,
                # bypassing LOG_REDACT_PII. Per-user audit attribution uses the oid;
                # the dedicated audit logger (core.audit) handles richer events.
                log_info(
                    "MCP request authorized via Entra identity",
                    entra_oid=oid,
                    entra_scp=claims.get("scp")
                    or claims.get("http://schemas.microsoft.com/identity/claims/scope"),
                    entra_azp=claims.get("azp") or claims.get("appid"),
                )
            else:
                # v1 access-key gate (when configured): reject before touching creds.
                allowed_keys = config.mcp_access_keys
                if allowed_keys:
                    presented = headers.get(b"x-mcp-access-key", b"").decode("utf-8", errors="ignore").strip()
                    if not _access_key_ok(presented, allowed_keys):
                        await _send_json_error(send, 401, "Invalid or missing X-MCP-Access-Key")
                        return

            token = headers.get(b"x-canvas-token", b"").decode("utf-8", errors="ignore").strip()

            if b"x-canvas-url" in headers:
                log_warning("Ignoring X-Canvas-URL header; Canvas API URL is server-pinned")

            if not token:
                await _send_json_error(send, 401, "Missing X-Canvas-Token header")
                return

            canvas_url = config.canvas_api_url.strip()
            if not canvas_url:
                log_error("CANVAS_API_URL is required in HTTP mode but is not configured")
                await _send_json_error(send, 500, "Server Canvas API URL is not configured")
                return

            set_request_credentials(
                RequestCredentials(api_token=token, api_url=canvas_url)
            )
            await self.app(scope, receive, send)
        finally:
            clear_http_request_context()


class CanvasOAuthMiddleware:
    """Bind the signed-in user's Canvas token to the request (Canvas OAuth mode).

    Runs inside FastMCP's HTTP app, after its auth middleware has checked the
    bearer token and swapped it for the user's stored Canvas token. Requests
    without a verified user pass through untouched: FastMCP's own endpoint
    guard answers them with the 401 sign-in challenge, and the OAuth routes
    (/authorize, /token, /auth/callback, ...) need no user.

    Fail-closed semantics:
    - A verified user whose Canvas user ID is not on
      MCP_CANVAS_ALLOWED_USER_IDS gets 403 (unless
      MCP_CANVAS_ALLOW_ANY_USER=true with the list empty).
    - The "HTTP request active" marker is always set, so a request that
      reaches a tool without credentials can never fall back to a server token.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        set_http_request_active(True)
        try:
            access_token = getattr(scope.get("user"), "access_token", None)
            if access_token is not None:
                from .core.canvas_oauth import canvas_user_allowed

                config = get_config()
                canvas_user_id = str(access_token.claims.get("canvas_user_id") or "")
                if not canvas_user_allowed(config, canvas_user_id):
                    await _send_json_error(
                        send, 403, "Canvas user not authorized for this MCP server"
                    )
                    return
                log_info(
                    "MCP request authorized via Canvas OAuth",
                    canvas_user_id=canvas_user_id,
                )
                set_request_credentials(
                    RequestCredentials(
                        api_token=access_token.token, api_url=config.canvas_api_url
                    )
                )
            await self.app(scope, receive, send)
        finally:
            clear_http_request_context()


def _canvas_oauth_startup_errors(config: Any) -> list[str]:
    """Return the reasons Canvas OAuth mode must not start (empty when ready)."""
    errors = []
    if config.entra_auth_enabled:
        errors.append(
            "CANVAS_OAUTH_ENABLED and ENTRA_AUTH_ENABLED cannot both be true: pick one sign-in."
        )
    if config.mcp_access_keys:
        errors.append("MCP_ACCESS_KEYS has no effect in Canvas OAuth mode: unset it.")
    if config.access_request_enabled:
        errors.append(
            "ACCESS_REQUEST_ENABLED works with Entra identities only: unset it "
            "in Canvas OAuth mode."
        )
    missing = [
        name
        for name, value in (
            ("CANVAS_OAUTH_CLIENT_ID", config.canvas_oauth_client_id),
            ("CANVAS_OAUTH_CLIENT_SECRET", config.canvas_oauth_client_secret),
            ("MCP_BASE_URL", config.mcp_base_url),
        )
        if not value
    ]
    if missing:
        errors.append(f"Canvas OAuth mode needs {', '.join(missing)}.")
    if config.mcp_base_url:
        # The base URL carries sign-in cookies and the Canvas callback, so it
        # must be HTTPS; plain http is for a server on this machine only.
        from urllib.parse import urlsplit

        base = urlsplit(config.mcp_base_url)
        local = base.hostname in {"localhost", "127.0.0.1", "::1"}
        if not base.hostname or not (
            base.scheme == "https" or (base.scheme == "http" and local)
        ):
            errors.append(
                "MCP_BASE_URL must start with https:// (http:// only for localhost)."
            )
    from .core.canvas_oauth import PROFILE_SCOPE

    if config.canvas_oauth_scopes and PROFILE_SCOPE not in config.canvas_oauth_scopes:
        errors.append(
            f"CANVAS_OAUTH_SCOPES must include {PROFILE_SCOPE}: the server reads "
            "each user's profile to check them against the allowlist."
        )
    if not config.mcp_canvas_allowed_user_ids and not config.mcp_canvas_allow_any_user:
        errors.append(
            "MCP_CANVAS_ALLOWED_USER_IDS is empty. List the Canvas user IDs "
            "allowed to use this server, or set MCP_CANVAS_ALLOW_ANY_USER=true "
            "to admit every Canvas user deliberately."
        )
    return errors


def create_server() -> FastMCP:
    """Create and configure the Canvas MCP server.

    fastmcp takes host/port at serve time (run()/uvicorn), not on the
    constructor — see _run_http_server.
    """
    config = get_config()
    auth = None
    if config.canvas_oauth_enabled:
        from .core.canvas_oauth import build_canvas_oauth_provider

        auth = build_canvas_oauth_provider(config)
    return FastMCP(name=config.mcp_server_name, auth=auth)


def register_all_tools(mcp: FastMCP, role: str = "all") -> None:
    """Register MCP tools based on the selected role profile.

    Args:
        mcp: FastMCP server instance
        role: One of "student", "educator", or "all" (default)
    """
    log_info(f"Registering Canvas MCP tools (role: {role})...")
    install_tool_result_contract(mcp)

    # Shared tools — always registered for all roles
    register_course_tools(mcp)
    register_shared_content_tools(mcp)
    register_shared_assignment_tools(mcp)
    register_shared_discussion_tools(mcp)
    register_shared_module_tools(mcp)
    register_shared_file_tools(mcp)
    register_shared_messaging_tools(mcp)
    register_media_gallery_tools(mcp)
    register_discovery_tools(mcp)
    # Caller-scoped identity: needs no roster permission, so every profile gets it.
    register_self_identity_tools(mcp)

    # Student-specific tools
    if role in ("student", "all"):
        register_student_tools(mcp)
        # Cross-course announcements and activity stream (read-only).
        register_student_feed_tools(mcp)
        # Read-only, scoped to groups the caller belongs to (tools/student_groups.py).
        register_student_group_tools(mcp)
        # Caller-scoped grade insight (scores + what-if calculator), read-only.
        register_student_grade_tools(mcp)
        # Read-only quiz awareness; never takes a quiz or reads questions.
        register_student_quiz_tools(mcp)
        # Tier 1 writes register only for tools the operator named in
        # STUDENT_WRITE_TOOLS (default: none). See tools/student_write.py.
        register_student_write_tools(mcp)
        # Calendar and planner reads; its writes follow the same
        # STUDENT_WRITE_TOOLS gate. See tools/student_calendar.py.
        register_student_calendar_tools(mcp)
        register_student_planner_tools(mcp)
        # Inbox: recipient lookup is always on; send_message and
        # reply_to_conversation are STUDENT_WRITE_TOOLS-gated like the rest.
        register_student_messaging_tools(mcp)

    # Educator-specific tools
    if role in ("educator", "all"):
        register_educator_assignment_tools(mcp)
        register_educator_course_tools(mcp)
        register_group_creation_tools(mcp)
        register_content_migration_tools(mcp)
        register_educator_discussion_tools(mcp)
        register_educator_module_tools(mcp)
        register_educator_file_tools(mcp)
        register_page_tools(mcp)
        register_educator_page_crud_tools(mcp)
        register_rubric_tools(mcp)
        register_peer_review_tools(mcp)
        register_peer_review_comment_tools(mcp)
        register_educator_messaging_tools(mcp)
        register_accessibility_tools(mcp)
        register_enrollment_tools(mcp)  # requires teacher-scoped roster access
        if get_config().execute_typescript_enabled:
            register_code_execution_tools(mcp)
        register_admin_tools(mcp)

    # Resources and prompts — always registered
    register_resources_and_prompts(mcp)

    log_info("All Canvas MCP tools registered successfully!")


async def _validate_token() -> tuple[bool, str]:
    """Validate the Canvas API token by calling /users/self.

    Returns:
        Tuple of (success, message). On success the message contains the
        authenticated user name; on failure it describes the error.
    """
    from .core.client import make_canvas_request

    try:
        response = await make_canvas_request("get", "/users/self")
        if isinstance(response, dict) and "error" in response:
            return (False, f"Token validation failed: {response['error']}")
        user_name = response.get("name", "Unknown") if isinstance(response, dict) else "Unknown"
        return (True, f"Authenticated as: {user_name}")
    except Exception as e:
        return (False, f"Token validation error: {type(e).__name__}: {e}")


def test_connection() -> bool:
    """Test the Canvas API connection."""
    log_info("Testing Canvas API connection...")

    try:
        async def test_api() -> bool:
            ok, message = await _validate_token()
            if ok:
                log_info(f"✓ API connection successful! {message}")
                return True
            else:
                log_error(message)
                return False

        return asyncio.run(test_api())

    except Exception as e:
        log_error("API test failed with exception", exc=e)
        return False


def _cmd_list_grants(args: argparse.Namespace) -> int:
    """List self-service access grants from the overlay store. Returns an exit code."""
    store = _access_store(get_config())
    if store is None:
        print("Access store unavailable (check ACCESS_* config + az login).")
        return 1
    grants = store.list_grants()
    if not grants:
        print("No self-service grants.")
        return 0
    for g in grants:
        print(f"{g.oid}\t{g.display_name}\t{g.upn}\t{g.granted_utc}")
    return 0


def _cmd_revoke(args: argparse.Namespace) -> int:
    """Revoke one self-service access grant by Entra OID. Returns an exit code."""
    store = _access_store(get_config())
    if store is None:
        print("Access store unavailable (check ACCESS_* config + az login).")
        return 1
    if store.revoke(args.revoke):
        print(f"revoked {args.revoke}")
        return 0
    print(f"oid not found: {args.revoke}")
    return 1


def main() -> None:
    """Main entry point for the Canvas MCP server."""
    parser = argparse.ArgumentParser(
        description="Canvas MCP Server - AI-powered Canvas LMS integration"
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Test Canvas API connection and exit"
    )
    parser.add_argument(
        "--config",
        action="store_true",
        help="Show current configuration and exit"
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="Transport protocol (default: stdio)"
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Host to bind HTTP server (default: 0.0.0.0)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8819,
        help="Port for HTTP server (default: 8819)"
    )
    parser.add_argument(
        "--role",
        choices=["student", "educator", "all"],
        default=None,
        help="Tool profile: student (~51 tools), educator (~96 tools), all (default: all)"
    )
    parser.add_argument(
        "--list-grants",
        action="store_true",
        help="List self-service access grants (hosted; needs az login) and exit"
    )
    parser.add_argument(
        "--revoke",
        metavar="OID",
        help="Revoke a self-service access grant by Entra OID and exit"
    )

    args = parser.parse_args()
    is_http = args.transport == "streamable-http"

    config = get_config()

    # Admin access-approval commands talk only to the overlay store (Azure, via
    # az login) — not Canvas — so dispatch them before the Canvas-credential /
    # HTTP-mode validation below, which they don't need.
    if args.list_grants:
        raise SystemExit(_cmd_list_grants(args))
    if args.revoke:
        raise SystemExit(_cmd_revoke(args))

    if config.canvas_oauth_enabled and not is_http:
        log_error(
            "CANVAS_OAUTH_ENABLED=true needs --transport streamable-http; the "
            "local (stdio) server signs in with CANVAS_API_TOKEN."
        )
        sys.exit(1)

    # HTTP mode: the Canvas URL is server-pinned and per-user tokens arrive via
    # X-Canvas-Token. A server token must NOT be set, or a missing request token
    # could silently fall back to it (mis-attributing actions to the operator).
    if is_http:
        if not config.canvas_api_url:
            log_error("CANVAS_API_URL is required in HTTP mode (the Canvas API URL is server-pinned)")
            sys.exit(1)
        # HTTP mode never calls validate_config() (that path is stdio's .env
        # check), so the cleartext-URL rejection has to be applied here too.
        # It matters more here than in stdio: the URL is server-pinned, so one
        # http:// typo leaks every caller's token, not just the operator's.
        if not validate_canvas_url_scheme():
            sys.exit(1)
        if config.canvas_api_token:
            log_error(
                "CANVAS_API_TOKEN must NOT be set in HTTP mode — clients supply their "
                "own token via the X-Canvas-Token header. Unset it and restart."
            )
            sys.exit(1)
        if config.canvas_oauth_enabled:
            # Canvas sign-in is the gate: FastMCP answers unauthenticated
            # requests with a 401 challenge, so the access-key and Entra
            # checks below do not apply (and Entra is refused here).
            oauth_errors = _canvas_oauth_startup_errors(config)
            for message in oauth_errors:
                log_error(message)
            if oauth_errors:
                log_error("Refusing to start Canvas OAuth mode.")
                sys.exit(1)
            if not config.mcp_canvas_allowed_user_ids:
                log_warning(
                    "The Canvas allowlist is empty and "
                    "MCP_CANVAS_ALLOW_ANY_USER=true: every Canvas user who signs "
                    "in may use this server."
                )
            if not config.canvas_oauth_scopes:
                log_warning(
                    "CANVAS_OAUTH_SCOPES is empty: a developer key with Enforce "
                    "Scopes will refuse every sign-in."
                )
        if config.entra_auth_enabled and not config.mcp_allow_unauthenticated:
            # Entra platform-auth trusts the X-MS-CLIENT-PRINCIPAL-ID header, which
            # is ONLY safe when Azure App Service auth actually fronts the endpoint
            # (it strips client-supplied X-MS-* headers). The app can't detect that
            # at runtime, so the operator must assert it explicitly — otherwise a
            # caller could forge the identity header and bypass auth. Require the
            # external-auth opt-in regardless of any (now-ignored) MCP_ACCESS_KEYS.
            log_error(
                "ENTRA_AUTH_ENABLED=true requires MCP_ALLOW_UNAUTHENTICATED=true — an "
                "explicit acknowledgment that an external authenticator (Azure App "
                "Service / Entra) fronts this endpoint and injects the trusted "
                "X-MS-CLIENT-PRINCIPAL identity. Refusing to start: without that "
                "platform, the identity header is client-spoofable."
            )
            sys.exit(1)
        if config.entra_auth_enabled and not config.mcp_entra_allowed_oids:
            # An empty OID allowlist must never mean "every tenant identity" by
            # omission (FERPA data): require a declaration, as above.
            if config.mcp_entra_allow_any_tenant_identity:
                log_warning(
                    "MCP_ENTRA_ALLOWED_OIDS is empty and "
                    "MCP_ENTRA_ALLOW_ANY_TENANT_IDENTITY=true: every "
                    "platform-authenticated tenant identity may use this server."
                    + (" ACCESS_REQUEST_ENABLED has no effect in this mode."
                       if config.access_request_enabled else "")
                )
            elif config.access_request_enabled:
                log_warning(
                    "MCP_ENTRA_ALLOWED_OIDS is empty: only identities granted "
                    "through the access-request overlay may use this server."
                )
            else:
                log_error(
                    "ENTRA_AUTH_ENABLED=true with an empty MCP_ENTRA_ALLOWED_OIDS. "
                    "Refusing to start. Set MCP_ENTRA_ALLOWED_OIDS, enable "
                    "ACCESS_REQUEST_ENABLED for overlay-only access, or set "
                    "MCP_ENTRA_ALLOW_ANY_TENANT_IDENTITY=true to admit every "
                    "tenant identity deliberately."
                )
                sys.exit(1)
        if (
            not config.canvas_oauth_enabled
            and not config.entra_auth_enabled
            and not config.mcp_access_keys
        ):
            # Secure-by-default: refuse to start an ungated endpoint unless the
            # operator has explicitly accepted that external auth fronts it.
            # Student education records are FERPA "Sensitive" data (U of I DAT01)
            # and must never be accessed without specific authorization, so a
            # silent fail-open here is a compliance failure, not a warning.
            if config.mcp_allow_unauthenticated:
                log_warning(
                    "HTTP mode has no MCP_ACCESS_KEYS, but MCP_ALLOW_UNAUTHENTICATED=true "
                    "is set — assuming external authentication (e.g. Entra/Easy Auth) "
                    "fronts this endpoint. The app-level key gate is DISABLED."
                )
            else:
                log_error(
                    "HTTP mode requires MCP_ACCESS_KEYS (the app-level auth gate). "
                    "Refusing to start an unauthenticated endpoint that can read and "
                    "write Canvas gradebooks. Set MCP_ACCESS_KEYS, or if an external "
                    "authenticator (Entra/Easy Auth) fronts this endpoint, set "
                    "MCP_ALLOW_UNAUTHENTICATED=true to opt in deliberately."
                )
                sys.exit(1)
    else:
        # stdio mode: .env credentials are required (single-user, env-based auth)
        if not validate_config():
            log_error(
                "Please set CANVAS_API_TOKEN and CANVAS_API_URL in your MCP "
                "client's env block, or in a .env file if you installed from a local clone"
            )
            log_error("Use the env.template file as a reference for a local clone")
            sys.exit(1)

    # Handle special commands
    if args.config:
        print("Canvas MCP Server Configuration:", file=sys.stderr)
        print(f"  Server Name: {config.mcp_server_name}", file=sys.stderr)
        print(f"  Transport: {args.transport}", file=sys.stderr)
        resolved_role = args.role or config.canvas_role
        print(f"  Tool Profile: {resolved_role}", file=sys.stderr)
        if is_http:
            print(f"  Host: {args.host}", file=sys.stderr)
            print(f"  Port: {args.port}", file=sys.stderr)
        else:
            print(f"  Canvas API URL: {config.canvas_api_url}", file=sys.stderr)
        print(f"  Debug Mode: {config.debug}", file=sys.stderr)
        print(f"  API Timeout: {config.api_timeout}s", file=sys.stderr)
        print(f"  Cache TTL: {config.cache_ttl}s", file=sys.stderr)
        sandbox_mode = config.ts_sandbox_mode
        if sandbox_mode not in {"auto", "local", "container"}:
            sandbox_mode = "auto"
        print(f"  Sandbox Enabled: {config.enable_ts_sandbox}", file=sys.stderr)
        if config.enable_ts_sandbox:
            print(f"  Sandbox Mode: {sandbox_mode}", file=sys.stderr)
            if config.ts_sandbox_timeout_sec > 0:
                print(
                    f"  Sandbox Timeout: {config.ts_sandbox_timeout_sec}s",
                    file=sys.stderr
                )
            if config.ts_sandbox_memory_limit_mb > 0:
                print(
                    f"  Sandbox Memory: {config.ts_sandbox_memory_limit_mb}MB",
                    file=sys.stderr
                )
            if config.ts_sandbox_cpu_limit > 0:
                print(
                    f"  Sandbox CPU Limit: {config.ts_sandbox_cpu_limit}s",
                    file=sys.stderr
                )
            if config.ts_sandbox_block_outbound_network:
                allowlist = config.ts_sandbox_allowlist_hosts or "canvas API only"
                print(
                    f"  Sandbox Network Allowlist: {allowlist}",
                    file=sys.stderr
                )
        if config.institution_name:
            print(f"  Institution: {config.institution_name}", file=sys.stderr)
        sys.exit(0)

    if args.test:
        if test_connection():
            log_info("All tests passed!")
            sys.exit(0)
        else:
            log_error("Connection test failed!")
            sys.exit(1)

    # Initialize audit logging (before any API calls)
    from .core.audit import init_audit_logging
    init_audit_logging()

    # Normal server startup
    if is_http:
        log_info(
            f"Starting Canvas MCP server in HTTP mode on {args.host}:{args.port}"
        )
        if config.canvas_oauth_enabled:
            log_info(
                "Credentials: Canvas OAuth sign-in; Canvas callback is "
                f"{config.mcp_base_url}/auth/callback; Canvas API URL is server-pinned"
            )
        else:
            log_info("Credentials: per-request via X-Canvas-Token header; Canvas API URL is server-pinned")
    else:
        log_info(f"Starting Canvas MCP server with API URL: {config.canvas_api_url}")

    if config.institution_name:
        log_info(f"Institution: {config.institution_name}")

    # Validate token on startup for stdio mode only
    if not is_http:
        try:
            ok, message = asyncio.run(_validate_token())
            if ok:
                log_info(f"✓ {message}")
            else:
                log_warning(
                    f"Token validation failed: {message}. "
                    "Check your CANVAS_API_TOKEN. Server will start anyway."
                )
        except Exception:
            log_warning(
                "Could not validate token on startup (network may be unavailable). "
                "Server will start anyway."
            )
        finally:
            # asyncio.run() creates and immediately closes its own event loop.
            # Any global httpx client or asyncio semaphore created during token
            # validation is now bound to that closed loop.  Reset them so they
            # are recreated fresh inside the event loop that mcp.run() starts.
            from .core import client as _client_module
            _client_module.http_client = None
            _client_module._http_client_loop_ref = None
            _client_module._request_semaphore = None
            _client_module._semaphore_loop_ref = None

    log_info("Use Ctrl+C to stop the server")

    # Create and configure server
    mcp = create_server()
    # Resolve role: CLI flag > env var > default
    role = args.role or config.canvas_role
    if role not in ("student", "educator", "all"):
        log_warning(f"Unknown role '{role}', defaulting to 'all'")
        role = "all"
    # Make the resolved role authoritative so runtime tool behavior (e.g.
    # list_courses reading get_config().canvas_role) matches the registered
    # profile even when the CLI --role flag overrides the CANVAS_ROLE env var.
    config.canvas_role = role
    log_info(f"Tool profile: {role}")

    # Which side-effect tools may exist at all (GHSA-hmr8). Resolved before
    # registering so a bad value stops startup instead of serving a guess.
    try:
        tool_policy = resolve_tool_policy(
            config.allowed_write_tools, "http" if is_http else "stdio"
        )
    except ToolPolicyError as exc:
        log_error(str(exc))
        sys.exit(1)

    register_all_tools(mcp, role=role)

    removed_tools = asyncio.run(apply_tool_policy(mcp, tool_policy))
    served = [tool.name for tool in asyncio.run(mcp.list_tools(run_middleware=False))]
    notice = policy_notice(tool_policy, served, "http" if is_http else "stdio")
    if notice:
        mcp.instructions = notice
    if tool_policy.enforced:
        log_info(
            f"Tool policy ({tool_policy.source}): removed {len(removed_tools)} "
            "side-effect tool(s) not allowed by ALLOWED_WRITE_TOOLS",
            removed=", ".join(removed_tools) or "none",
        )
    else:
        log_info(
            f"Tool policy ({tool_policy.source}): all registered tools available; "
            "set ALLOWED_WRITE_TOOLS to restrict tools that change Canvas"
        )

    try:
        if is_http:
            _run_http_server(mcp, host=args.host, port=args.port)
        else:
            mcp.run()
    except KeyboardInterrupt:
        log_info("\nShutting down server...")
    except Exception as e:
        log_error("Server error", exc=e)
        sys.exit(1)
    finally:
        # Cleanup HTTP client resources (stdio mode only — HTTP uses per-request clients)
        if not is_http:
            from .core.client import cleanup_http_client

            try:
                asyncio.run(cleanup_http_client())
            except RuntimeError:
                pass  # Event loop already closed — safe to ignore
        log_info("Server stopped")


def build_http_app(mcp: FastMCP) -> Any:
    """Build the ASGI app for HTTP transport with the credential middleware."""
    # fastmcp: http_app() replaces v1 streamable_http_app(); streamable
    # HTTP is the default transport and the endpoint stays mounted at /mcp.
    # CanvasCredentialMiddleware passes lifespan scopes through, so the
    # inner app's lifespan (required by fastmcp) still runs under uvicorn.
    #
    # stateless_http=True: every request is self-contained (credentials arrive
    # per-request via X-Canvas-Token; no tool uses server-initiated session
    # features), so keeping an in-memory session table only creates a failure
    # mode — an App Service recycle drops it, and mcp-remote hangs forever on
    # the resulting stale-session 404 instead of re-initializing (issue #159).
    if get_config().canvas_oauth_enabled:
        # The Canvas token is known only after FastMCP's auth middleware has
        # checked the bearer token, so this middleware must run inside the app.
        from starlette.middleware import Middleware

        return mcp.http_app(
            stateless_http=True, middleware=[Middleware(CanvasOAuthMiddleware)]
        )
    return CanvasCredentialMiddleware(mcp.http_app(stateless_http=True))


def _run_http_server(mcp: FastMCP, host: str, port: int) -> None:
    """Run the MCP server with HTTP transport and credential middleware."""
    import uvicorn

    app = build_http_app(mcp)

    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="info",
    )
    server = uvicorn.Server(config)
    import anyio

    anyio.run(server.serve)


if __name__ == "__main__":
    main()
