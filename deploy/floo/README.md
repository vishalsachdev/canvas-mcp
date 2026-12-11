# Canvas MCP on Floo

**Audience:** a small team (a course staff, a lab, a department pilot) that wants one shared,
authenticated streamable-HTTP instance of [canvas-mcp](https://github.com/vishalsachdev/canvas-mcp)
without running a VM or a container platform themselves.

**Scope:** the multi-user **hosted HTTP** deployment, like [`deploy/azure/`](../azure/). The
default single-user **stdio** server needs none of this. For an institution-wide rollout behind
campus SSO, use the Azure/Entra specification instead: Floo does not provide an Entra-style
identity gate in front of the app, so this guide uses the server's own per-person access keys
(the v1 gate described in §3.5 of the Azure spec). That is a reasonable posture for a named,
small group; it is not a substitute for SSO + MFA at institutional scale.

[Floo](https://getfloo.com) runs web apps in production for agents: hosting, managed Postgres,
sign-in, scheduled jobs, file storage, secrets/env, and logs, all managed through its MCP server
and API. Canvas MCP needs only the hosting, secrets, and logs parts; it is stateless and stores
no Canvas data.

**In this folder:**

| File | Purpose |
|---|---|
| `README.md` | This guide |
| `env.example` | The environment to set on the Floo app (secrets included; fill placeholders) |

---

## 1. How it fits together

The repo's `Dockerfile` already starts the right thing for a hosted deployment:

```
canvas-mcp-server --transport streamable-http --host 0.0.0.0 --port ${PORT:-${WEBSITES_PORT:-8819}}
```

with `EXECUTE_TYPESCRIPT_ENABLED=false` and `ENABLE_DATA_ANONYMIZATION=true` baked in. Floo
builds and runs that image, terminates TLS, injects `PORT`, and holds the configuration below as
app environment variables / secrets. The defining decisions from the Azure spec carry over
unchanged:

1. **The server holds no Canvas credential.** Do not set `CANVAS_API_TOKEN`; the startup guard
   refuses to boot in HTTP mode if it is present. Every caller sends their own Canvas token per
   request (`X-Canvas-Token`), and Canvas enforces what that caller may see.
2. **The Canvas API URL is server-pinned.** Set `CANVAS_API_URL` once; a client-supplied
   `X-Canvas-URL` is ignored and logged, so there is no SSRF surface.
3. **The endpoint is gated.** HTTP mode refuses to start with no gate configured. Here the gate
   is `MCP_ACCESS_KEYS`: one key per person, so a key can be revoked without rotating everyone
   else's. Do **not** set `MCP_ALLOW_UNAUTHENTICATED=true` (that setting means "an external
   authenticator is the gate", which is the Azure/Entra pattern, not this one), and do not set
   `ENTRA_AUTH_ENABLED` (the `X-MS-CLIENT-PRINCIPAL-ID` header is only trustworthy behind Azure
   App Service ingress).

## 2. Deploy

Floo apps are managed through its MCP server, so the deploy is something your agent does with
you, not a separate CLI to learn:

1. Connect your MCP client to Floo: remote server `https://api.getfloo.com/mcp` (Streamable
   HTTP), authenticated with OAuth or an `Authorization: Bearer <your Floo API key>` header.
   See the [Floo MCP docs](https://getfloo.com/docs/guides/mcp).
2. Ask the agent to create a Floo app from this repository (it builds the root `Dockerfile`)
   and to set the environment from [`env.example`](env.example) as app secrets. Generate one
   long random access key per person for `MCP_ACCESS_KEYS` (comma-separated) and share each
   key with only its owner, out of band.
3. Deploy. Floo gives the app an HTTPS URL; the MCP endpoint is `https://<your-app>/mcp`.
   Add a custom domain in Floo if you want a stable institutional hostname.

Minimum environment (full list in `env.example`):

```
CANVAS_API_URL=https://<your-canvas>/api/v1
MCP_ACCESS_KEYS=<key-for-person-1>,<key-for-person-2>
EXECUTE_TYPESCRIPT_ENABLED=false
ALLOWED_WRITE_TOOLS=none
# CANVAS_API_TOKEN must NOT be set; MCP_ALLOW_UNAUTHENTICATED and
# ENTRA_AUTH_ENABLED must stay unset/false
```

Notes on the settings, mirroring the Azure spec:

- `ALLOWED_WRITE_TOOLS=none` starts read-only. Add exactly the write tools a workflow needs,
  by name, after review; unknown names stop startup, which is what you want.
- Keep `EXECUTE_TYPESCRIPT_ENABLED=false` explicitly, so the posture survives image upgrades.
  The sandbox network guard is implemented inside Node and can be bypassed by spawning other
  binaries in the image (Azure spec §5.2); on a shared internet-reachable instance that is a
  token-exfiltration path for every authorized caller.
- `ENABLE_DATA_ANONYMIZATION=true` ships in the image. Turning it off is a privacy decision;
  make it deliberately, after your own review (Azure spec §8.3).
- Turn on `LOG_ACCESS_EVENTS` / `LOG_EXECUTION_EVENTS` and read the logs in Floo. Access logs
  record opaque identifiers only; keep `LOG_REDACT_PII=true`.

To add or remove a person, edit `MCP_ACCESS_KEYS` in the app's environment and redeploy (or
restart) the app. Removing a key revokes that person immediately; there is no other session
state to clear, because the server runs `stateless_http=True`.

## 3. Client configuration

Callers connect through the `mcp-remote` proxy (stdio to streamable-http), sending both their
access key and their own Canvas token as headers:

```jsonc
{
  "command": "npx",
  "args": [
    "-y", "mcp-remote", "https://<your-app>/mcp",
    "--header-file", "<absolute path to a headers file>"
  ]
}
```

The headers file holds one `Name: value` per line:

```text
X-MCP-Access-Key: <your personal access key>
X-Canvas-Token: <your Canvas token>
```

Keep both values out of `args`: other processes on the machine can read every argument from
the process list, so a secret passed with `--header` is exposed there. With `--header-file`
only the file's path appears; make the file readable only by its owner (`chmod 600` on macOS
or Linux). Each user obtains their own Canvas API token (Canvas → Account → Settings → New
Access Token, or your institution's request process); tokens expire, and an expired token
surfaces as Canvas's `401` relayed by the server.

## 4. Smoke test

1. `POST /mcp` with no headers returns `401` (the access-key gate is on; nothing is public).
2. The same request with a valid `X-MCP-Access-Key` but no `X-Canvas-Token` is refused
   (per-user Canvas credentials are required, never a shared server token).
3. An authenticated `initialize` handshake through the client config above returns the
   expected server name, and one real read tool call returns Canvas data.

## 5. Privacy boundary

The server is a tool provider; the model lives in the client. Canvas data flows
Canvas → this server → MCP client → whatever model that client uses, so hosting the server on
Floo does not by itself keep student data inside an institutional boundary. The tier analysis
and minimum recommended posture in the Azure spec (§8) apply here unchanged; in particular,
scope identifiable-student-data workflows (grading, analytics, messaging) to clients whose
model layer your institution has approved, keep anonymization on unless reviewed, and treat
the access-key list as the record of who was authorized. If your review requires campus SSO,
MFA, or a contractual data boundary with the hosting provider, that is the Azure/Entra
deployment, not this one.
