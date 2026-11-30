# [Grok bot canvas-mcp] Scoped architecture-hardening plan: model-sync check, drift checks, ratchets

**Repo:** canvas-mcp
**File:** verify/, tests/, src/canvas_mcp/tools/discovery.py, .github/workflows/canvas-mcp-testing.yml
**Priority:** normal
**Requested by:** Vishal, 2026-11-28
**Authored and committed by:** [Grok bot canvas-mcp]

## What to change

This is a plan for a Claude session. It is not an order. It needs Vishal's approval before any branch or PR.
Work in a sibling worktree. Run ruff, mypy, pytest, npm test, and verify/run.py before any PR.
Do not change Canvas request contracts, tool names, or returned text.

1. Model-sync check. Add a `Models: <source files>` header to each file in verify/tla/ and verify/lean/.
   Add a CI check that fails when a listed source file changes without a spec change or a
   `Model-unchanged: <reason>` commit trailer. Start with core/write_confirmation.py,
   core/client.py, tools/student_write.py, and code_api/client.ts. Size: small.
2. Drift checks. Add a test that every registered tool name appears in AGENTS.md (it names 102 of 128 today).
   Check the code-API listing in tools/discovery.py against one source. Size: small.
3. Ratchet test (tests/test_ratchets.py). Pin baselines that may only go down:
   `except Exception` in tools/ (50), `global` statements (16), module-level mutable containers outside core/,
   `Any` in tools/, and `any` in code_api/*.ts (22).
   Add one rule that each process-wide cache checks is_http_request_active(), to finish the #489 audit. Size: small to medium.
4. Optional, after characterization tests: a StrEnum and a pure reducer for group_creation run and operation status
   (tools/group_creation.py). Keep the Canvas calls and returned status text identical. Size: medium.
5. Optional, later: one shared error helper, migrated one file at a time. Keep the leading "Error" text exact,
   because core/tool_results.py reads it. Size: large.

## Why

The repo already has Lean and TLA+ checks in verify/ and a pinned CI job. The gap is that the models are hand-written,
and nothing fails when the code they model changes. Items 1 to 3 close that gap and the drift risks cheaply.
This overlaps with item 4 of the 2026-10-23 formal-verification audit and the generated-catalog idea in the #157 design notes.
It does not reopen them. Full TLA+ or Lean coverage of all tools is out of scope.
The inspiration is a public architecture-hardening prompt from X (@uwwgo, post 2126620868000276729).
Only the parts that fit this repo are used.

## Notes

- Related: #489 (caller-boundary audit), #157 (sandbox), #484.
- Measured on main b2905fc (2026-11-27). Counts are grep and AST counts, not run results.
- No student data and no live Canvas use are needed.
- Per Vishal's rules, a Grok bot does not implement this. Hand it to a Claude session.
