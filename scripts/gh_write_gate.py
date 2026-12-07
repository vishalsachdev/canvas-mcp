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

Limits. The hook sees only the command text. A command name held in a variable
or produced by a substitution (`$G pr merge`) is not resolved. It does not see `gh` run from
inside a script file, a Python or Node one-liner, or a shell function. Those
paths have their own ask rules (`python -c`, `bash -c`) or go to the classifier.
"""

from __future__ import annotations

import fnmatch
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
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
INTERPRETERS = {"node", "ruby", "perl", "php", "osascript", "deno", "bun"}
SOURCE_WORDS = {"eval", "source", "."}
PIPES = {"|", "|&"}
DECLARE_WORDS = {"export", "declare", "typeset", "local", "readonly"}
# Environment names that may sit directly before a gh read.
SAFE_ENV = {
    "NO_COLOR", "CLICOLOR", "CLICOLOR_FORCE", "GH_FORCE_TTY", "GH_PROMPT_DISABLED",
    "GH_NO_UPDATE_NOTIFIER", "GH_REPO", "GH_HOST", "GH_TOKEN", "GITHUB_TOKEN",
    "GH_ENTERPRISE_TOKEN", "LC_ALL", "LANG", "TZ", "COLUMNS",
}  # fmt: skip
# A pager override is safe only when it turns the pager off.
PAGER_ENV = {"GH_PAGER", "PAGER"}
# Names that make gh launch another program or read another config.
RISKY_ENV = {
    "GH_BROWSER", "BROWSER", "GH_PAGER", "PAGER", "GH_EDITOR", "EDITOR", "VISUAL",
    "GIT_EDITOR", "GH_CONFIG_DIR", "GH_PATH", "PATH", "XDG_CONFIG_HOME", "HOME",
    "LD_PRELOAD", "DYLD_INSERT_LIBRARIES",
}  # fmt: skip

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
        elif ch == "#" and not in_double and (i == 0 or text[i - 1] in " \t\n;&|("):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end  # a comment runs to the end of the line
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


def _segments(text: str) -> list[tuple[str, list[str]]]:
    """Split flattened shell text into simple commands.

    Each item is the operator that came before the command and its words. A
    redirection does not end a command: its target is dropped and the words
    that follow stay with the same command.
    """
    lexer = shlex.shlex(text, posix=True, punctuation_chars=OPERATOR_CHARS)
    lexer.whitespace_split = True
    lexer.commenters = ""
    segments: list[tuple[str, list[str]]] = [("", [])]
    skip_target = False
    for token in lexer:
        if token and all(c in OPERATOR_CHARS for c in token):
            if "<" in token or ">" in token:
                skip_target = True
            else:
                segments.append((token, []))
                skip_target = False
        elif skip_target:
            skip_target = False
        else:
            segments[-1][1].append(token)
    return [(op, words) for op, words in segments if words]


def _is_gh(word: str) -> bool:
    """True when the word names gh, or is a shell pattern that can select it."""
    base = os.path.basename(word)
    if base in ("gh", "gh.exe"):
        return True
    if "$" in base or not any(c in base for c in "*?[{"):
        return False
    if not any(c in base for c in "gh"):
        return False  # a bare `*` or `?` is a file list, not a command name
    options = [base]
    brace = re.fullmatch(r"(.*)\{([^{}]*)\}(.*)", base)
    if brace:
        head, body, tail = brace.groups()
        options = [head + alt + tail for alt in body.split(",")]
    return any(o == "gh" or fnmatch.fnmatchcase("gh", o) for o in options)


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
            if args[i] in ("--help", "--version") and i == len(args) - 1:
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
        elif rest[j] == "--help" and j == len(rest) - 1:
            return None
        elif rest[j].startswith("-"):
            return f"gh {top} {rest[j]}: flag before the subcommand"
        else:
            sub = rest[j]
            break
    if sub is None:
        return None  # `gh pr` prints the group's help
    after = rest[j + 1 :]
    if after == ["--help"]:
        return None  # help for one subcommand; a later flag could turn it off
    if top == "auth" and sub == "status":
        for a in after:
            if a.startswith("-") and a.partition("=")[0] not in AUTH_STATUS_FLAGS:
                return f"gh auth status {a} can print a token"
        return None
    if sub in READS.get(top, ()):
        return None
    return f"gh {top} {sub} is not a known read"


def _runs_code(name: str) -> bool:
    return name in SHELLS or name in INTERPRETERS or name.startswith("python")


def _feeds_interpreter(op: str, rest: list[str], inner_gh: bool) -> str | None:
    """Reason to ask when gh output would be executed, or None.

    Covers `gh ... | bash`, `gh ... | xargs sh -c`, `eval "$(gh ...)"`,
    `bash <(gh ...)` and `bash -c "$(gh ...)"`. A pipe into an interpreter that
    was given its own program (`python3 -c ...`, `jq`) only passes data.
    """
    name = os.path.basename(rest[0])
    args = rest[1:]
    if op in PIPES:
        if _runs_code(name):
            positional = [a for a in args if not a.startswith("-")]
            own_program = any(a in ("-c", "-e", "-m") for a in args)
            if not positional and not own_program:
                return f"gh output is piped into {name}"
        if name == "xargs" and any(_runs_code(os.path.basename(a)) for a in args):
            return "gh output is passed to an interpreter through xargs"
    if not inner_gh:
        return None
    if name in SOURCE_WORDS and any(SUBST in a for a in args):
        return f"gh output is run by {name}"
    if _runs_code(name):
        first_positional = next((a for a in args if not a.startswith("-")), None)
        for n, a in enumerate(args):
            after_flag = n > 0 and args[n - 1] in ("-c", "-e")
            if a == SUBST and (after_flag or a is first_positional):
                return f"gh output is run by {name}"
    return None


def _env_reason(assignments: list[str], strict: bool) -> str | None:
    """Reason to ask because of an environment setting, or None.

    strict: the assignments sit directly before `gh`, so only known-safe names
    pass. Otherwise they are set elsewhere in the command and only names that
    make gh launch another program ask.
    """
    for assignment in assignments:
        name, _, value = assignment.partition("=")
        if name in PAGER_ENV and value in ("", "cat"):
            continue
        if strict and name not in SAFE_ENV:
            return f"{name} is set for a gh command"
        if not strict and name in RISKY_ENV:
            return f"{name} is set in a command that runs gh"
    return None


def decide(command: str) -> str | None:
    """Return a reason to ask, or None when every `gh` call in it is a read."""
    mentions_gh = bool(GH_WORD.search(command))
    try:
        flat, inner = _flatten(command)
        segments = _segments(flat)
    except ValueError as exc:
        if mentions_gh:
            return f"could not parse a command that mentions gh ({exc})"
        return None
    for sub_command in inner:
        reason = decide(sub_command)
        if reason:
            return reason
    saw_gh = mentions_gh
    inner_gh = any(GH_WORD.search(x) for x in inner)
    loose: list[str] = []
    for op, words in segments:
        direct: list[str] = []
        k = 0
        while k < len(words):
            if ASSIGNMENT.match(words[k]):
                direct.append(words[k])
            elif words[k] not in PREFIX_WORDS:
                break
            k += 1
        rest = words[k:]
        if not rest or rest[0] in DECLARE_WORDS:
            loose += direct + [w for w in rest[1:] if ASSIGNMENT.match(w)]
            continue
        reason = _feeds_interpreter(op, rest, inner_gh) if saw_gh else None
        if reason:
            return reason
        if _is_gh(rest[0]):
            saw_gh = True
            reason = _env_reason(direct, strict=True) or _classify(rest[1:])
        else:
            for n, word in enumerate(rest[1:], start=1):
                if _is_gh(word):
                    saw_gh = True
                    reason = _env_reason(direct, strict=True) or _classify(
                        rest[n + 1 :]
                    )
                    if reason:
                        break  # a wrapper such as find can launch gh many times
            if not reason and any(os.path.basename(w) in SHELL_RUNNERS for w in rest):
                for word in rest[1:]:
                    if not word.startswith("-") and not _is_gh(word):
                        reason = decide(word)
                        if reason:
                            break
        if reason:
            return reason
    if saw_gh:
        return _env_reason(loose, strict=False)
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
