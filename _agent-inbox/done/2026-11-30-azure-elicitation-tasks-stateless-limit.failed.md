# [Grok bot canvas-mcp] Elicitation and Tasks vs the stateless Azure deployment: pick a direction

**Repo:** canvas-mcp
**File:** src/canvas_mcp/server.py, deploy/azure/README.md
**Priority:** normal
**Requested by:** Vishal, 2026-11-30
**Authored and committed by:** [Grok bot canvas-mcp]
**Needs Vishal:** yes

## Context

The claude.com article [MCP servers can now ship skills, run tasks, and more](https://claude.com/resources/articles/skills-over-mcp-tasks-and-more) describes four features: Skills over MCP, Tasks, Elicitation, and File Uploads. All four are in the open MCP spec or its extensions.

This server runs in two ways:

- **STDIO.** One live session per user.
- **Azure App Service.** It starts with `--transport streamable-http` and builds the app with `mcp.http_app(stateless_http=True)` in `src/canvas_mcp/server.py` (around line 910).

The code comment at that line gives the reason for stateless mode. Each request is self-contained, because credentials arrive per request in `X-Canvas-Token`. The comment says no tool uses server-initiated session features. It also says an in-memory session table only creates a failure mode: an App Service recycle drops it, and `mcp-remote` then hangs on the stale-session 404 instead of re-initializing (issue #159). `deploy/azure/README.md` documents the same choice and says not to add server-side session state without revisiting it.

## Problem

- **Elicitation** needs the server to ask the client a question in the middle of a tool call. That is a server-initiated request, which stateless mode was chosen to avoid. Whether Elicitation can work inside one stateless request on the pinned versions (fastmcp 4.1.2, mcp 2.2.0) is **unverified**. It is not proven impossible.
- **Tasks** need state that outlives the request and survives a recycle. An in-memory task store would be lost on every App Service recycle. A durable store would be new infrastructure.
- **Skills over MCP and File Uploads** look fine on both deployments.
- The `skills/` folder holds 8 skills. The server does not serve them over MCP today on either deployment.

## Options

In every option, keep the confirmation-token flow as the fallback. Not every client supports Elicitation.

- **A. Stateful Azure mode toggle.** Add an opt-in session mode and a durable task store. Fix the #159 stale-session hang first, so a recycle makes clients re-initialize instead of hanging. Largest change and the largest operations cost.
- **B. Document the limit.** Tell Azure users that Elicitation and Tasks are not available there. Keep the confirmation-token flow on Azure. No code change.
- **C. STDIO only for now.** Defer Elicitation and Tasks to STDIO and leave Azure stateless.
- **D. Spike first.** Test per-request Elicitation in stateless mode on the current pins. Use the result to choose between A, B, and C. Test only against a local server with a fake client. No live Canvas and no student data.

## Ask

Vishal picks a direction before any code change. A Grok bot does not implement this. Hand it to a Claude session after the decision.

## Notes

- Related: #159 (stale-session hang), #157 (sandbox).
- Related: the 2026-11-28 scoped hardening plan item. Its model-sync check should land before anyone touches confirmation code.
- No student data and no live Canvas use are needed for any option.

## Result

[Claude control], 2026-12-15, approved by Vishal the same day. Closed as superseded. The project is in maintenance mode, which takes no new features.
