#!/usr/bin/env python3
"""PreToolUse hook: ask before any `gh` command that is not a known read.

Registered for the Bash tool in `.claude/settings.json`. It replaces the blanket
`Bash(gh:*)` ask rule, which prompted on every read (`gh pr view`, `gh run list`,
`gh api` GET).

The hook names the reads and asks on everything else, so it fails closed: an
unknown subcommand, an extension, an alias, an unknown `gh api` flag, a command
it cannot parse, or a crash in the hook itself all produce a prompt. A list of
write commands cannot do that (PR #630 review, rounds 1 and 2).

For a read the hook prints nothing, so the normal permission flow still applies.

Limits. The hook sees only the command text. It does not see `gh` run from
inside a script file, a Python or Node one-liner, or a shell function. Those
paths have their own ask rules (`python -c`, `bash -c`) or go to the classifier.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys

GH_WORD = re.compile(r"(?<![\w-])gh(?![\w-])")
OPERATOR_CHARS = ";&|()<>"
SUBST = "__SUBST__"

# Words that can stand before the command word of a simple command.
PREFIX_WORDS = {
    "do", "then", "else", "elif", "if", "while", "until", "!", "{", "}",
    "time", "command", "exec", "nohup", "builtin", "sudo", "env",
}  # fmt: skip
# Commands that run a string argument as shell code.
SHELL_RUNNERS = {
    "bash", "sh", "zsh", "dash", "ksh", "fish", "eval", "ssh", "su", "watch",
    "parallel", "script",
}  # fmt: skip
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

# group -> subcommands that only read. Anything absent asks.
READS: dict[str, set[str]] = {
    "pr": {"view", "list", "diff", "checks", "status"},
    "issue": {"view", "list", "status"},
    "run": {"view", "list", "watch"},
    "workflow": {"view", "list"},
    "release": {"view", "list"},
    "repo": {"view", "list"},
    "label": {"list"},
    "cache": {"list"},
    "ruleset": {"view", "list", "check"},
    "project": {"view", "list", "item-list", "field-list"},
    "discussion": {"view", "list"},
    "extension": {"list"},
    "alias": {"list"},
    "config": {"get", "list"},
    "agent-task": {"view", "list"},
}
# Top-level commands that only read, whatever follows.
TOP_READS = {"help", "version", "status", "search"}
AUTH_STATUS_FLAGS = {"--hostname", "--active", "-a", "--json", "--jq", "-q", "--template"}

API_VALUE_FLAGS = {"--header", "--jq", "--template", "--cache", "--hostname", "--preview"}
API_BOOL_FLAGS = {"--paginate", "--slurp", "--include", "--silent", "--verbose"}
API_SHORT_VALUE = set("Hqtp")
API_SHORT_BOOL = set("i")
READ_METHODS = {"GET", "HEAD"}


def _closing(text: str, start: int) -> int:
    """Index just past the `)` that closes a `(` opened before `start`."""
    depth, i = 1, start
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "'":
            end = text.find("'", i + 1)
            if end < 0:
                raise ValueError("unterminated quote")
            i = end + 1
            continue
        if ch == '"':
            i += 1
            while i < len(text) and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            if i >= len(text):
                raise ValueError("unterminated quote")
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unbalanced parenthesis")


def _flatten(text: str) -> tuple[str, list[str]]:
    """Lift command substitutions out and turn unquoted newlines into `;`.

    Returns the flattened text and the lifted inner commands.
    """
    out: list[str] = []
    inner: list[str] = []
    i, in_double = 0, False
    while i < len(text):
        ch = text[i]
        two = text[i : i + 2]
        if ch == "\\":
            if two == "\\\n" and not in_double:
                i += 2
                continue
            out.append(two)
            i += 2
        elif ch == "'" and not in_double:
            end = text.find("'", i + 1)
            if end < 0:
                raise ValueError("unterminated quote")
            out.append(text[i : end + 1])
            i = end + 1
        elif ch == '"':
            in_double = not in_double
            out.append(ch)
            i += 1
        elif two == "$(" or (two in ("<(", ">(") and not in_double):
            end = _closing(text, i + 2)
            inner.append(text[i + 2 : end - 1])
            out.append(SUBST)
            i = end
        elif ch == "`":
            end = i + 1
            while end < len(text) and text[end] != "`":
                end += 2 if text[end] == "\\" else 1
            if end >= len(text):
                raise ValueError("unterminated backtick")
            inner.append(text[i + 1 : end])
            out.append(SUBST)
            i = end + 1
        elif ch == "\n" and not in_double:
            out.append(" ; ")
            i += 1
        else:
            out.append(ch)
            i += 1
    if in_double:
        raise ValueError("unterminated quote")
    return "".join(out), inner


def _segments(text: str) -> list[list[str]]:
    """Split flattened shell text into simple commands, as word lists."""
    lexer = shlex.shlex(text, posix=True, punctuation_chars=OPERATOR_CHARS)
    lexer.whitespace_split = True
    lexer.commenters = ""
    segments: list[list[str]] = [[]]
    for token in lexer:
        if token and all(c in OPERATOR_CHARS for c in token):
            segments.append([])
        else:
            segments[-1].append(token)
    return [s for s in segments if s]


def _is_gh(word: str) -> bool:
    return os.path.basename(word) in ("gh", "gh.exe")


def _skip_repo_flag(args: list[str], i: int) -> int | None:
    """If args[i] selects a repository, return the index after it."""
    a = args[i]
    if a in ("-R", "--repo"):
        return i + 2
    if a.startswith("--repo=") or (a.startswith("-R") and len(a) > 2):
        return i + 1
    return None


def _classify_api(args: list[str]) -> str | None:
    method: str | None = None
    fields = body = False
    endpoint: str | None = None
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a.startswith("--"):
            name, eq, value = a.partition("=")
            if name == "--method":
                if not eq:
                    if i >= len(args):
                        return "gh api: --method has no value"
                    value = args[i]
                    i += 1
                method = value.upper()
            elif name in ("--field", "--raw-field"):
                fields = True
                i += 0 if eq else 1
            elif name == "--input":
                body = True
                i += 0 if eq else 1
            elif name in API_VALUE_FLAGS:
                i += 0 if eq else 1
            elif name not in API_BOOL_FLAGS:
                return f"gh api: unknown flag {name}"
        elif a.startswith("-") and len(a) > 1:
            for pos, ch in enumerate(a[1:], start=1):
                rest = a[pos + 1 :]
                if ch in API_SHORT_BOOL:
                    continue
                if ch == "X":
                    if not rest and i >= len(args):
                        return "gh api: -X has no value"
                    method = (rest or args[i]).upper()
                    i += 0 if rest else 1
                elif ch in "fF":
                    fields = True
                    i += 0 if rest else 1
                elif ch in API_SHORT_VALUE:
                    i += 0 if rest else 1
                else:
                    return f"gh api: unknown flag -{ch}"
                break
        elif endpoint is None:
            endpoint = a
    if endpoint is not None and endpoint.strip("/").lower() == "graphql":
        return "gh api graphql can run a mutation"
    if body:
        return "gh api --input sends a request body"
    if method is None:
        return "gh api with a field flag sends a POST" if fields else None
    if method in READ_METHODS:
        return None
    return f"gh api -X {method} changes GitHub"


def _classify(args: list[str]) -> str | None:
    """Reason to ask for `gh <args>`, or None when it is a known read."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        skip = _skip_repo_flag(args, i)
        if skip is None:
            if args[i] in ("--help", "--version"):
                return None
            return f"gh {args[i]}: unknown global flag"
        i = skip
    if i >= len(args):
        return None  # bare `gh` prints help
    top, rest = args[i], args[i + 1 :]
    if top in TOP_READS:
        return None
    if top == "api":
        return _classify_api(rest)
    if top not in READS and top != "auth":
        # An unknown word can be an extension or alias: it runs with any flags.
        return f"gh {top} is not a known read"
    sub: str | None = None
    j = 0
    while j < len(rest):
        skip = _skip_repo_flag(rest, j)
        if skip is not None:
            j = skip
        elif rest[j] == "--help":
            return None
        elif rest[j].startswith("-"):
            return f"gh {top} {rest[j]}: flag before the subcommand"
        else:
            sub = rest[j]
            break
    if sub is None:
        return None  # `gh pr` prints the group's help
    after = rest[j + 1 :]
    if after[:1] == ["--help"]:
        return None
    if top == "auth" and sub == "status":
        for a in after:
            if a.startswith("-") and a.partition("=")[0] not in AUTH_STATUS_FLAGS:
                return f"gh auth status {a} can print a token"
        return None
    if sub in READS.get(top, ()):
        return None
    return f"gh {top} {sub} is not a known read"


def decide(command: str) -> str | None:
    """Return a reason to ask, or None when every `gh` call in it is a read."""
    if not GH_WORD.search(command):
        return None
    try:
        flat, inner = _flatten(command)
        segments = _segments(flat)
    except ValueError as exc:
        return f"could not parse a command that mentions gh ({exc})"
    for sub_command in inner:
        reason = decide(sub_command)
        if reason:
            return reason
    for words in segments:
        k = 0
        while k < len(words) and (words[k] in PREFIX_WORDS or ASSIGNMENT.match(words[k])):
            k += 1
        words = words[k:]
        if not words:
            continue
        if _is_gh(words[0]):
            reason = _classify(words[1:])
        else:
            reason = None
            for n, word in enumerate(words[1:], start=1):
                if _is_gh(word):
                    reason = _classify(words[n + 1 :])
                    break
            if not reason and any(
                os.path.basename(w) in SHELL_RUNNERS for w in words
            ):
                for word in words[1:]:
                    if GH_WORD.search(word) and not _is_gh(word):
                        reason = decide(word)
                        if reason:
                            break
        if reason:
            return reason
    return None


def _ask(reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": f"gh write gate: {reason}",
                }
            }
        )
    )


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except ValueError:
        if GH_WORD.search(raw):
            _ask("could not read the hook input")
        return 0
    if not isinstance(payload, dict) or payload.get("tool_name") != "Bash":
        return 0
    command = (payload.get("tool_input") or {}).get("command") or ""
    if not isinstance(command, str):
        return 0
    try:
        reason = decide(command)
    except Exception as exc:  # noqa: BLE001 - fail closed on any gate bug
        reason = f"the gate failed ({type(exc).__name__})" if GH_WORD.search(command) else None
    if reason:
        _ask(reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
