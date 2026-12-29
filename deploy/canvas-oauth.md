# Canvas OAuth sign-in for a hosted server

A hosted (HTTP) Canvas MCP server can sign users in through Canvas with a
developer key that your Canvas admin creates. Users then sign in with their
normal Canvas login instead of pasting a personal access token, and the key's
scopes limit which Canvas API routes the server can reach at all.

This is off by default and changes nothing for anyone else: the local (stdio)
server still uses `CANVAS_API_TOKEN`, and an HTTP server without it still takes
each caller's `X-Canvas-Token`. Background: [issue #236](https://github.com/vishalsachdev/canvas-mcp/issues/236);
scope inventory: [tools/oauth](../tools/oauth/README.md).

## How it works

1. An MCP client (Claude Code, Claude Desktop, `mcp-remote`, ...) connects to
   `<MCP_BASE_URL>/mcp`, gets a 401 sign-in challenge, and registers itself.
2. The user's browser goes to Canvas, signs in, and approves the key.
3. Canvas sends the browser back to `<MCP_BASE_URL>/auth/callback`. The server
   exchanges the code for the user's Canvas tokens, reads the user's profile,
   and checks the user's Canvas user ID against the allowlist. A user who is
   not on it, or an admin acting as another user, sees an error page; the
   server revokes the token Canvas issued and keeps nothing.
4. The server stores the user's Canvas tokens encrypted and gives the MCP
   client its own token, which only points at them. Every request checks the
   Canvas token, refreshes it shortly before it expires, and checks the
   allowlist again.

The server uses FastMCP's `OAuthProxy`, because Canvas has no dynamic client
registration.

## Ask your Canvas admin for a developer key

An **API** developer key (Admin > Developer Keys > + API Key) with:

- **Redirect URIs:** `<MCP_BASE_URL>/auth/callback`, one per server
  (for example `https://mcp.example.edu/auth/callback`, and
  `http://localhost:8819/auth/callback` for local testing).
- **Enforce Scopes** on, with the scopes for the tools you want to offer. It
  must include `url:GET|/api/v1/users/:user_id/profile`: the server reads each
  user's profile to identify them. [tools/oauth](../tools/oauth/README.md) maps
  each tool's Canvas calls to scopes.
- **Allow Include Parameters** on, if the tools you offer rely on `include[]`.
  Off, Canvas silently leaves the included data out.
- The key's state set to **On**. A key that is off makes Canvas answer the
  sign-in with `unauthorized_client`.

The admin gives you the key's client ID and secret. Keep the secret out of
source control.

## Configure the server

| Setting | Value |
|---|---|
| `CANVAS_API_URL` | Your Canvas, e.g. `https://canvas.example.edu/api/v1` |
| `CANVAS_OAUTH_ENABLED` | `true` |
| `CANVAS_OAUTH_CLIENT_ID`, `CANVAS_OAUTH_CLIENT_SECRET` | From the key |
| `CANVAS_OAUTH_SCOPES` | The key's scopes, separated by spaces or commas |
| `MCP_BASE_URL` | The server's public URL, e.g. `https://mcp.example.edu`. `https://` is required except on localhost. |
| `MCP_CANVAS_ALLOWED_USER_IDS` | Canvas user IDs allowed to use the server. See "The allowlist" below. |
| `MCP_CANVAS_ALLOW_ANY_USER` | `true` to admit every Canvas user, only when the list is empty |
| `CANVAS_OAUTH_AUTHENTICATION_PROVIDER` | Optional: a Canvas authentication provider such as `saml`, to skip a login discovery page |
| `FASTMCP_HOME` | A directory on persistent storage for sign-in state |

The server refuses to start in this mode with `CANVAS_API_TOKEN`,
`MCP_ACCESS_KEYS`, `ENTRA_AUTH_ENABLED` or `ACCESS_REQUEST_ENABLED` set, with
an empty allowlist (unless `MCP_CANVAS_ALLOW_ANY_USER=true`), or with scopes that
leave out the profile route. `ALLOWED_WRITE_TOOLS` applies as usual; the key's
scopes are a second limit on top of it.

Run it with HTTP transport behind a TLS-terminating proxy:

```bash
canvas-mcp-server --transport streamable-http --host 0.0.0.0 --port 8819
```

## The allowlist

Users are matched by Canvas user ID, which is unique across your Canvas.
Login IDs are not used: Canvas allows the same login ID under different
authentication providers, and the login ID in a user's profile is not
necessarily the one they signed in with.

- **Finding a user's ID:** have them try to sign in. The refusal is logged with
  their Canvas user ID. An admin can also see it in the user's Canvas profile
  URL (`/users/<id>`).
- **Removing a user:** take their ID off the list and restart the server.
  Their next request is refused. The server does not revoke their Canvas
  token, though: it stays in the sign-in store, which keeps it for up to a
  year, and Canvas refresh tokens do not expire. To end it in Canvas as well,
  the user can remove the integration under Account > Settings > Approved
  Integrations.
- **Admins acting as a user** ("Act as User") cannot sign in, even as a listed
  user: Canvas marks such tokens, and the server refuses them.
- `CANVAS_OAUTH_AUTHENTICATION_PROVIDER` only chooses the login page; it does
  not limit who can sign in.

## Operating notes

- **Sign-in state** (registered clients, and Canvas's token replies: the
  tokens plus the user's Canvas ID and display name, encrypted) lives under
  `FASTMCP_HOME`. Without persistent storage, a restart signs everyone out.
  The encryption keys are derived from the client secret, so a new secret also
  signs everyone out.
- **Run one replica.** The state is a local file store and is not shared
  between processes.
- **Proxy timeouts:** MCP responses can stream; allow a few minutes.
- **Logs** record the Canvas user ID of each authorized request and of each
  refused sign-in, never tokens, names or email addresses.

## Connecting a client

Clients that support MCP OAuth connect with just the URL, for example
`claude mcp add --transport http canvas https://mcp.example.edu/mcp`. Clients
that do not can go through `npx mcp-remote https://mcp.example.edu/mcp`. Either
way the first connection opens a browser for the Canvas sign-in.

## Troubleshooting

| Symptom | Cause |
|---|---|
| Canvas answers the sign-in with `unauthorized_client` | The key is off, or not enabled for this Canvas account. |
| Canvas answers with `invalid_scope` | `CANVAS_OAUTH_SCOPES` asks for a scope the key does not have. |
| Sign-in lands on a discovery or landing page for another Canvas | Set `CANVAS_OAUTH_AUTHENTICATION_PROVIDER`. |
| "This Canvas account is not allowed to use this MCP server" | The user's Canvas user ID is not on the allowlist. The server log shows it. |
| "Signing in while acting as another Canvas user is not allowed" | An admin is using "Act as User". Stop acting as them, then sign in again. |
| A tool fails with 401 "Insufficient scopes on access token" | The key lacks a scope that tool needs. Add it to the key and to `CANVAS_OAUTH_SCOPES`; users must then sign in again to get a token with it. |
