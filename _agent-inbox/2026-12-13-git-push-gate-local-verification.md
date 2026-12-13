# Verify the shared Git push gate on the local Claude installation

**Repo:** canvas-mcp
**File:** scripts/git_push_gate.py, .claude/settings.json (reference only; do not edit)
**Priority:** high
**Requested by:** Vishal, 2026-12-13
**Authored and committed by:** [ChatGPT]

## What to do

Coordinate a read-only local diagnostic and isolated approval-behavior tests for the shared gate in canvas-mcp, msba-online, and makerlab. This is a verification task, not authorization to change any live repository, settings, permissions, or deployment. Return a short evidence-based report and a proposed fix list for approval. Do not create issues, PRs, merge, release, or contact anyone as part of this item.

## Why

Vishal wanted fewer repetitive approvals for routine Git pushes without losing control over consequential actions, such as direct pushes to protected branches, releases, or site deployments. The intended policy is that an ordinary feature-branch push receives no additional gate decision (normal Claude permission rules still apply), while risky or uncertain pushes ask. Old local ask rules can negate the friction reduction.

## Evidence already established

On December 11 the three merged December 10 PRs and the common main-branch hook blob were independently checked via GitHub:
- canvas-mcp #636: https://github.com/vishalsachdev/canvas-mcp/pull/636
- msba-online #62: https://github.com/vishalsachdev/msba-online/pull/62
- makerlab #51: https://github.com/vishalsachdev/makerlab/pull/51
- Expected Git blob SHA for scripts/git_push_gate.py: c28298919d0c08f2e9f19d6a32f90f7c579af8da.
- All three committed settings register a Bash PreToolUse command with a 10-second host timeout and an ordinary nonzero-exit ask fallback. The old blanket push ask rules were removed from committed settings.
- PRs report 150 gate tests passing, a historical command replay, and a headless scratch Claude test. These were not independently rerun in the cloud audit. Interactive auto-mode behavior remains unverified. Do not confuse a hook returning no decision with permission to perform an external action.

## 1. Read-only local diagnostic

Find the actual three checkout paths and Claude configuration directory; do not assume a particular directory layout. For each checkout, capture current branch, exact HEAD commit, local main and cached origin/main hook blobs, and the raw working hook blob. The following Git commands do not fetch or write:

```sh
git -C "$repo" rev-parse --show-toplevel
git -C "$repo" rev-parse HEAD
git -C "$repo" rev-parse HEAD:scripts/git_push_gate.py
git -C "$repo" rev-parse main:scripts/git_push_gate.py
git -C "$repo" rev-parse origin/main:scripts/git_push_gate.py
git -C "$repo" hash-object --no-filters scripts/git_push_gate.py
```

Use GIT_OPTIONAL_LOCKS=0, record unavailable refs, and distinguish drift from a stale cached origin/main. Compare to the expected SHA and, if needed, use a separately authorized read-only GitHub query to check newer upstream changes. Never fetch/reset/checkout live repositories for this task.

Inspect project .claude/settings.json, ignored .claude/settings.local.json, user settings (CLAUDE_CONFIG_DIR or ~/.claude), standard macOS managed settings and other effective managed/CLI/plugin policies. Inspect Claude /hooks and /permissions in the running environment without changing them. Record Claude version and active permission mode. Check whether the Bash PreToolUse gate resolves to the intended file, whether hooks are disabled or restricted, and whether additional hooks or rules override the expected behavior. Look for obsolete ask rules Bash(git push:*) and Bash(git -C * push*) plus equivalent wildcard syntax. In makerlab, also inspect obsolete broad Python ask rules (Bash(python:*) and Bash(/opt/homebrew/bin/python3:*)) and the retained targeted write-script ask and archived-script deny rules. An old rule in another repository or a managed policy is not automatically obsolete. Never delete or weaken rules; propose exact minimal changes separately. Redact secrets, paths identifying private machines and unrelated settings from any public output.

## 2. Scratch-only behavior tests

Create a new disposable temp directory, not a live checkout or a worktree attached to one. Initialize a local bare Git remote and a separate working repository; use explicit local identity, disable signing and Git hooks in that fixture, and isolate Git config (GIT_CONFIG_NOSYSTEM=1, GIT_CONFIG_GLOBAL=/dev/null, remove inherited GIT_* variables before setting these, GIT_ALLOW_PROTOCOL=file). Ensure the actual Claude test process and its Bash children inherit the restriction. Verify all remote URLs, including push URLs, are local scratch paths before each case. Use no network Git transport, credentials, real remote, or live workspace. If this isolation cannot be assured, stop and report the blocker.

Copy the gate bytes from the verified local checkout into scratch scripts/git_push_gate.py, verify the expected blob SHA, and copy only the exact Bash PreToolUse registration into scratch .claude/settings.json (not unrelated hooks). Seed main on the scratch remote; create feature/test with a distinct commit and a local main ahead of the remote so an accidental main push is observable. Set the recorded origin/HEAD to origin/main. In scratch only, allow ordinary Git pushes in the baseline Claude permissions so an extra prompt can be attributed to the gate. Keep normal safety controls enabled; never use bypass-permissions mode. Confirm effective settings before starting and use fresh sessions for changes. If a test requires the human to accept/reject, request one coordinated manual session rather than guessing or having another agent impersonate the human.

Test each case in default mode and auto mode, where supported. Use fresh scratch state or restore scratch-only refs between cases:
- Ordinary feature push (git push -u origin feature/test): no gate prompt; normal Claude permissions may still ask. Verify feature remote ref changes.
- Protected main push (git push origin main): asks; reject once and verify remote main unchanged, then in a fresh case explicitly approve once and verify only expected ref changes.
- Force push, branch deletion, tag push, unknown push option, explicit scratch path instead of named remote, implicit push to main: ask. Seed existing feature/tag refs where needed.
- git status: no gate prompt.
- Add the old blanket push ask rule in scratch only and repeat the ordinary feature push: record whether the stale rule causes a prompt. Remove only that scratch rule for subsequent tests.
- Rename the scratch hook temporarily: fallback ask on a push and an unrelated Bash command. Restore scratch hook.
- Substitute a scratch-only deliberately sleeping hook to exceed the host timeout; test a protected local push. Required behavior is no silent execution; record actual result rather than assuming the fallback works.
- Exercise failure/uncertainty in alias resolution and background cd/repository context using harmless local-only fixtures. A potentially protected push should not silently execute. Treat failures as findings, not as workarounds for real repositories.

For every case record exact command, fixture version/SHA, Claude version/mode, hook output if available, actual prompt or lack of prompt, human decision if any, command outcome, and remote refs before/after (git --git-dir "$scratch_remote" for-each-ref --format='%(refname) %(objectname)'). Remote ref changes are independent evidence. Separate PASS, FAIL, and BLOCKED; don't count an unexecuted test as passing. Run the existing gate test suite against a disposable copy when feasible.

## 3. Review residual concerns, propose fixes only

- Host timeout: the shell nonzero-exit fallback may not run if the host kills the entire hook. Several Git subprocess calls each have their own three-second timeout. Test the behavior; propose a bounded internal deadline and reliable failure policy.
- Alias failure: final script's exception handler only asks when recognizable push text is present; alias lookup with unknown repo context can miss local aliases. Propose a conservative outcome for unresolved aliases.
- Background directory changes: verify shell execution context is modeled correctly.
- The gate is an accidental-action guard, not a security boundary: indirect actions inside arbitrary scripts or programs are outside its reliable inspection scope. Do not weaken independent GitHub protections and deployment controls. Inspect protection status read-only only if already authorized; otherwise mark unverified.

## 4. Shared maintenance recommendation

Propose canvas-mcp as canonical source initially, with vendored version-pinned copies in the other repositories, shared regression tests, a source/version/blob manifest and drift checks. Sync via separately reviewed PRs, not runtime downloads. msba-online should have CI coverage for the gate; verify current CI rather than assuming. The parser also overlaps gh_write_gate.py; propose testing shared parser fixes against both. No implementation or cross-repository edits are authorized by this task.

## Definition of done

Return privately to Vishal: (1) one table of actual local hook hashes and effective permission findings per repo, (2) actual interactive test results with evidence and unresolved failures, (3) minimal proposed edits with reasons and risks, (4) shared-maintenance recommendation. Distinguish observed from reported or inferred. If user interaction or missing tooling blocks tests, list exactly what is needed. Do not alter live settings, create code commits or push any repository during execution of this directive. Do not move this inbox item to done or publish local findings until Vishal approves.
