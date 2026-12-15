# CLAUDE.md

Guidance for developing the Canvas MCP server. Agents *using* the server: see [AGENTS.md](./AGENTS.md).
Design: [internal/architecture.md](internal/architecture.md). Long-form rules and the reasons behind them: [internal/dev-reference.md](internal/dev-reference.md). Completed work: [internal/project-history.md](internal/project-history.md), `CHANGELOG.md`.
Codex reads `AGENTS.md`, not this file; its "Developing this server" section points here, so keep development rules in this file only. Paths, flags, symbols and issue states below were checked on 2026-09-30.

## Commands
- Install `uv pip install -e .`; run `canvas-mcp-server` (`--test`, `--config`); `.env` holds `CANVAS_API_TOKEN` and `CANVAS_API_URL`.
- Weekly stats job: `.github/workflows/impact-stats.yml` (Mondays 15:00 UTC, or `gh workflow run impact-stats.yml`) collects, deploys and commits the stats to `main`. Secrets `IMPACT_STATS_TOKEN` (fine-grained PAT: Contents write, Administration read; expires 2027-12-04) and `CLOUDFLARE_API_TOKEN` (Pages Edit), variable `CLOUDFLARE_ACCOUNT_ID`. A local run reads `CF_API_TOKEN` from `~/.env`; no token goes in the repo.
- Before committing: `uv run python -m pytest tests/ -v -rf`. TypeScript changes: `npm test` and `npm run build`.

## Git Workflow - ASK FIRST
- Before a feature or significant change, ask: feature branch or `main`? Defaults: new tool `feature/`, bug `fix/`, docs or typo may go straight to `main`. Prefixes: `feature/`, `fix/`, `docs/`, `refactor/`.
- The primary checkout stays on `main`, clean and read-only. One PR = one sibling worktree `canvas-mcp-<slug>` from `origin/main`; never reuse it for another issue; remove it and the branch (local and remote) after merge.
- After a sibling PR merges, rebase surviving worktree branches and rerun tests. Before tagging, run the suite in the primary checkout on the merged commit (its `.env` sets a token that worktrees and CI lack).
- `main` requires a PR plus `test-enhancements` and `lint`; the admin can bypass the review requirement.
- Run `./scripts/install-hooks.sh` once per clone. `fixes|closes|resolves #N` mid-sentence in a commit or PR body closes the issue on merge: rephrase (`closed [issue 172]`) or set `ALLOW_CLOSING_KEYWORD=1`. A trailer that opens a line (`Closes #173`) is allowed.
- Release steps and publish-race fixes: [internal/release-checklist.md](internal/release-checklist.md). Breaking changes need a minor bump.

## Coding Standards
- Type hints on every function; PEP 604 unions (`X | Y`), enforced by ruff UP.
- Tools use `@mcp.tool()` with `@validate_params`, and every tool carries annotations (`tests/test_tool_metadata.py` fails a bare decorator).
- All Canvas calls are async and go through `make_canvas_request()`; paginate every list endpoint.
- Course identifiers are `str | int` resolved with `get_course_id()`; dates go out through `format_date()`.
  Code that needs a numeric course ID (paths, context codes, comparisons) uses `resolve_numeric_course_id()`, which returns `(id, error)` and never yields an unvalidated string. `get_course_id()` matches the same way and refuses unknown aliases; explicit `sis_course_id:` forms keep their validated pass-through behavior.
- Canvas POST/PUT needs `use_form_data=True`, `/conversations` included.
- Errors: dict tools return an `"error"` key; string tools return `"Error ..."`. `accessibility.py` and the read/structure tools in `modules.py` (`get_course_structure`) return JSON-stringified errors; the `modules.py` write tools return plain text; keep each function's local convention.
- Privacy: student IDs preserved, names anonymized at the client layer (`core/client.py`: `_endpoint_anonymization_mode()` picks the tier, `_anonymize_for_endpoint()` applies it); a new endpoint must be checked against the tier rules.
- Show course codes, not IDs, in user-facing output; handle published and unpublished states.

## Testing and behavioral evidence
- New tools need meaningful automated coverage: success, failure, boundary and safety behavior.
- A reproducible bug gets a failing regression first; watch it fail for the intended reason.
- Assert outgoing request contracts and forbidden side effects, from an independent requirement, not from the implementation's own output.
- Use a real client with controlled HTTP transport when the risk is serialization, retries, pagination or error classification.
- Never send live Canvas writes to verify a patch. Never weaken an assertion to get a green run.
- Lean/TLA+ (`verify/`) only for consequential state, ownership or termination invariants; pair with implementation regressions.
- Report what was verified, what failed and what was skipped.

## Documentation Maintenance
- Source of truth: agents `AGENTS.md`; humans `tools/README.md`; machine `tools/TOOL_MANIFEST.json`; `README.md` is the entry point.
- New tool: update `tools/README.md`, then `AGENTS.md`, then `TOOL_MANIFEST.json`. Touch `README.md` only for a major feature. No tool usage docs in this file.
- `docs/` is the public Cloudflare Pages root and deploys manually with `scripts/deploy_site.sh` (a bare `wrangler pages deploy docs/` ignores `.assetsignore` and publishes `triage/`, `audits/`, `superpowers/`); nothing internal goes there.
- The site's version, tool and skill counts and GitHub stats come from `scripts/sync_site_facts.py` (CI runs `--check`): change the source, then run it; never hand-edit those numbers.
- `internal/` is deny-by-default in `.gitignore`; un-ignore only a file meant to be public. `internal/session-history.md` stays untracked.
- High-impact outward commands are gated by one global hook on Vishal's machine, `~/.claude/hooks/outward-action-gate.py` (since 2026-12-11): `gh pr merge`, releases, secrets, workflow runs, `gh api` writes, and `wrangler`, `vercel` and `az webapp` commands that are not reads ask; comments, edits, labels and reads do not. This repo no longer carries its own `gh` gate or deploy-tool ask rules.
- `git push` is gated by the PreToolUse hook `scripts/git_push_gate.py` (same registration): a plain push of a local branch to an unprotected branch of a configured remote runs; a push to `main`, `staging` or another name in its `PROTECTED` list asks, as do a force push, a tag, a delete and anything it cannot read. Tests: `tests/test_git_push_gate.py`. The same file is copied to makerlab and msba-online; change all three together.
- `.claude/settings.json` asks before `execute_typescript` under the server names `canvas-api`, `canvas`, `canvas-mcp` and `canvas_api`. Under another server name only the server-side gates apply (`EXECUTE_TYPESCRIPT_ENABLED` plus `ALLOWED_WRITE_TOOLS`): add its ask rule.
- Triage briefs stay local under gitignored `internal/issue-triage/`. The routine reads its cutoff from tracked `internal/triage-cutoff.txt` (one UTC timestamp) and rewrites that file when a run finishes. Do not commit briefs. A local brief still names the person and the technical issue only: no affiliation, evaluation status, timeline, or competing products. The daily triage routine is paused since 2026-12-07.

## Hosted Deployment
- **Paused (Vishal, 2026-12-11)** under the Instructure API Policy; do not restart it without his decision. The project is in maintenance mode: security, dependency and data-safety fixes only; no new tools, hosting guides or sign-in methods.
- **Azure cost (checked 2026-12-13):** the app and its staging slot are stopped and billed $0.00 for 2026-11-13 to 2026-12-13. The App Service plan is shared with other apps and costs the same without this one. The container registry ($5.09 in those 30 days, a flat fee) also holds the image of another running app, so it stays and is not a cost of this project alone. The paused instance adds no cost. Resource names and the queries are in `internal/ops-hosted.local.md`.
- A private, Entra-gated Azure instance served Gies course staff. Its URL, app IDs, deploy details and key holders stay out of this repo; they live in the gitignored `internal/ops-hosted.local.md`.
- HTTP mode: each caller sends `X-Canvas-Token`; `CANVAS_API_TOKEN` must never be set (startup guard); read-only unless `ALLOWED_WRITE_TOOLS` is set.
- Merging to `main` does not deploy production. It deploys on a `v*` tag or `gh workflow run deploy-prod.yml --ref main`; `staging` deploys on push.

## Adoption numbers
- Never print a PyPI download count. Quote stars, forks and contributors, re-pulled from the GitHub API that day, with the date.
- Do not repeat "over 18,000 clones" or "UMich selected it as sole candidate" without a primary source.
- **Michigan adoption has a primary source (recorded 2026-12-03).** U-M ITS wrote to Vishal on 2026-09-30 that "the Canvas MCP service at Michigan is based on your open source project"; it is the Canvas connector in their M-Connectors service, which had "recently" gone live (https://its.umich.edu/computing/ai/m-connectors/canvas; the page blocks scripted fetches, so its text is not checked here). U-M presented it at the Michigan Canvas User Conference on 2026-10-30 with credit to this project. Say "Michigan's Canvas MCP service is based on this project" or "adopted by Michigan". "Sole candidate" still has no source: in July 2026 a second project was also under consideration. The emails are in Vishal's mail, thread "questions about the Canvas MCP project".
- Do not imply a campus security review: the only Illinois artifact is Adam King's LRA, and the public hosted server is retired.

## Current Focus
- [ ] **#157** sandbox egress is mitigated, not closed (self-hosted only; `execute_typescript` is disabled on hosted). The JS guard fails closed at the socket level since PR 582; child processes, native bindings and DNS answers are still outside it. Needs an egress proxy or network namespace.
- [ ] **#236** OAuth2 developer-key flow: additive only, blocked on admin access to pilot a scoped key.
- [ ] **#172** Canvas Quizzes tools: blocked on a New-Quizzes-enabled sandbox (PR #191 was closed as unverifiable).
- [x] **#418 to #421** shipped (#438, #437, #436, #435; #421 part 2 via #442 and the anonymous-update refusal via #446; issue closed by 2026-10-07).
- [x] **v1.16.0** released 2026-10-24 (PR #530, tag on `b3f06c7`; Release + `.mcpb` with attestation, PyPI wheel + sdist with provenance, Registry latest, prod `azure-gies-b3f06c7` per the Kudu docker log, site from the tag plus current stats): security release; GHSA-hmr8, GHSA-7pp5, GHSA-7mj9 and GHSA-qf6c published 2026-10-25 04:11 UTC. Breaking: the local sandbox needs Node.js 22.18+.
- [ ] **v1.16.0 advisory CVEs** — follow up on the four requested IDs in the [repository advisories](https://github.com/vishalsachdev/canvas-mcp/security/advisories).
- [x] **v1.16.1** [published](https://github.com/vishalsachdev/canvas-mcp/releases/tag/v1.16.1) 2026-11-05 UTC on GitHub and [PyPI](https://pypi.org/project/canvas-mcp/1.16.1/). The release locks FastMCP 4.1.2 (#531), requires `fastmcp>=4.1.2,<5` for fresh installs (#548), and includes #535, #541 and #542.
- [x] **v1.17.0** [published](https://github.com/vishalsachdev/canvas-mcp/releases/tag/v1.17.0) 2026-11-09 on GitHub and [PyPI](https://pypi.org/project/canvas-mcp/1.17.0/), tag on `fc2fad2`. Breaking: strict course identifiers (#567), `create_rubric` refuses an assignment that already has a rubric, and an empty Entra allowlist needs an explicit setting (#563).
- [x] **v1.18.0** [published](https://github.com/vishalsachdev/canvas-mcp/releases/tag/v1.18.0) 2026-11-12 on GitHub and [PyPI](https://pypi.org/project/canvas-mcp/1.18.0/), tag on `635f2d3`. Breaking: the TypeScript sandbox network guard fails closed in local and container mode (#582). Verified: Release and `.mcpb` attestation, Registry latest, prod `azure-gies-635f2d3` in the Kudu docker log, and the site. Not verified: container mode with a real runtime. Follow-up: the production `NODE_OPTIONS --require=` path is unquoted.
- [x] **v1.19.0** [published](https://github.com/vishalsachdev/canvas-mcp/releases/tag/v1.19.0) 2026-11-20 22:16 CST on GitHub and [PyPI](https://pypi.org/project/canvas-mcp/1.19.0/), tag on `ec0a012`. Breaking: local (stdio) servers are read-only unless `ALLOWED_WRITE_TOOLS` is set (#600, #601). Verified: Release and `.mcpb` attestation, Registry latest, prod `azure-gies-ec0a012` in the Kudu docker log, and the site.
- [x] **v1.20.0** [published](https://github.com/vishalsachdev/canvas-mcp/releases/tag/v1.20.0) 2026-12-11 19:14 CST on GitHub and [PyPI](https://pypi.org/project/canvas-mcp/1.20.0/) (#639, by control). Adds the access notice for the Instructure API Policy (#638), `list_planner_items`, and the off-by-default Kaltura tools; grading tools no longer replace a grade silently. No production deploy ran: the hosted instance is paused.
- [ ] **Maintenance mode** since 2026-12-11 (#641): security, dependency and data-safety fixes only. Canvas MCP is off for Vishal's own agents too (Policy 3(j)); his Canvas work uses direct scripts in `~/.claude/scripts/`.
- [ ] **OSS Verify** — enrollment merged in [theorem-labs/oss-verify#8](https://github.com/theorem-labs/oss-verify/pull/8). The HTML harness follow-up [#42](https://github.com/theorem-labs/oss-verify/pull/42) merged with independent parser checks and mutation cases still outstanding. Python proof work remains paused. Describe the project as enrolled and route findings privately to vishal@illinois.edu.
- [ ] **OSS Scanner** — [Anthropic's enrollment PR #1115](https://github.com/anthropics/oss-scanner/pull/1115) remains open pending human review.
- Hosted operational follow-ups are tracked privately; keep account identifiers and credential status out of public instructions.
- [ ] [#489](https://github.com/vishalsachdev/canvas-mcp/issues/489) — finish the caller-boundary audit for HTTP course-policy and discussion caches.
- [ ] Watch, no owner: Agent Plugins packaging (blocked on credential delivery; triggers in project-history).

## Roadmap
- [ ] Grok/xAI integration research and pilot.

## Backlog
- [ ] Module templates; bulk module creation from JSON/YAML; module duplication across courses.
- [ ] Page templates; bulk page creation from markdown; page versioning tools.
- [ ] 2026-09-06 security review follow-ups: check `docs/superpowers/plans/2026-09-06-security-review-followups.md` for items PR #360 did not cover.

## Session Log
> Full history: `internal/session-history.md`, local-only and untracked since 2026-08-20. Do not re-add it to git.

### 2026-12-11: maintenance mode; Canvas MCP off for every agent; skills moved to scripts
- Control released **v1.20.0** (#639; access notice #638): GitHub 2026-12-11 19:14 CST and PyPI. No `deploy-prod.yml` run for the tag (latest is v1.19.0 on 11-21), as expected with the hosted instance paused. Merged #641 (maintenance mode; the Gies hosted instance recorded as paused, Vishal 2026-12-11) and deployed the site. Control merged #642 (one global outward gate; the repo's `gh` gate removed).
- Closed #637 and #510; put #635 on hold (`blocked-upstream`); each got a comment linking the Instructure API Policy and `/policy`. The reply to U-M (Zhen Qian; Cc Sean DeMonner, Matthew Jones) was staged; Vishal reports he sent it, but Sent Items did not show it by 21:40 CST.
- Canvas MCP is off for every agent (Policy 3(j)): user-level deny rules for the five server names, `canvas-api` disabled in badm554 and badm372, both Codex configs off. The direct-script route stays, under the token declared for updating Canvas and Codex Edu analysis (SR #2567198). `~/.claude` `bb5cee7`: new read-only `canvas_course_read.py`; `canvas_inplace_edit.py` edits every discussion and announcement over GraphQL and gains `--print-updated-at`; six skills repointed. Four Codex rounds (all P1/P2 fixed), 66 offline tests, live read-only checks on 70436. Not verified: a live discussion write.
- **Next:** confirm the U-M email in Sent Items and watch for U-M's answer on the policy. The five `canvas-lms` plugin skills (accessibility auditor, course builder, course QC, morning check, week plan) still call MCP: retire or port them. Push `~/.claude` (`bb5cee7`, `95a9ded`) and `gies-ai-skills` when Vishal says. `~/.claude/settings.json` holds the deny rules uncommitted, beside another agent's edits. #635 waits on Instructure. Carried from 12-07: the Kaltura tools against a real KAF, the `AGENTS.md` role counts, the Bugbot planner finding on #607, the TypeScript grading existing-grade check, relink the claude.ai GitHub connection before re-enabling the routine, two inbox items (11-28 hardening plan, 11-30 Azure elicitation), renew `IMPACT_STATS_TOKEN` before 2027-12-04, #484, the #301/#302 reporter question, `fastmcp` 4.2.0 and `mcp` 2.3.0, the #545 edge cases, the parked `canvas-mcp-unused-code` worktree.
