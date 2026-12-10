#!/usr/bin/env python3
"""PreToolUse hook: ask before a `git push` that can publish.

Registered for the Bash tool in `.claude/settings.json`. It replaces the blanket
`Bash(git push:*)` ask rule, which prompted on every push, a feature-branch push
for a pull request included.

The hook lets one kind of push through without a prompt: a plain push of a local
branch to a branch of a configured remote, when that branch is not a protected
one (`main`, the remote's default branch, `staging` and the other names in
`PROTECTED`), and no git setting widens the push (`push.followTags`,
`remote.<name>.mirror`, `remote.<name>.push`). Everything else asks, so it fails closed: a force push, a tag, a
delete, `--all`, an unknown flag, a URL instead of a remote, a destination it
cannot work out, a command it cannot parse, or a crash in the hook itself.

For an allowed push the hook prints nothing, so the normal permission flow still
applies.

Where the destination is not written in the command (`git push`, `git push
origin`, `git push origin HEAD`), the hook reads the current branch and the push
settings from the repository. It then asks if an earlier part of the same
command could change them (`git checkout`, a script, a subshell with `cd`).

Limits. The hook sees only the command text and the repository as it is before
the command runs. It guards against a mistaken push, not against a command
written to deceive it. It does not see a push made from inside a script file, a
Makefile target or a program. A subcommand held in a variable (`git $X origin main`)
asks only when the command text also contains "push" somewhere. A git alias
is followed to the built-in it names; an alias that runs a shell command asks
if it holds the word "push". A short destination is checked against local tags
only. A URL rewritten by `url.<base>.pushInsteadOf` is not followed.

Paths are read as POSIX paths. Where Python runs on Windows paths, a push after
a `cd`, or with `git -C`, can ask although it is a plain branch push; the
tests for those cases are skipped there.

The shell parsing (`_closing`, `_flatten`, `_segments`) is the tested parser of
`gh_write_gate.py` in vishalsachdev/canvas-mcp, plus the file-descriptor fix in
`_flatten`. This file has no imports outside the standard library, so it can be
copied to another repository as it is.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys

GIT_WORD = re.compile(r"(?<![\w.-])git(?![\w-])")
OPERATOR_CHARS = ";&|()<>"
SUBST = "__SUBST__"
GIT_TIMEOUT = 3

# Destination branches that always ask. fnmatch patterns.
PROTECTED = (
    "main", "master", "trunk", "develop", "staging", "production", "prod",
    "release", "release/*", "deploy", "deploy/*", "gh-pages",
)  # fmt: skip

# Words that can stand before the command word of a simple command.
PREFIX_WORDS = {
    "do", "then", "else", "elif", "if", "while", "until", "!", "{", "}",
    "time", "command", "exec", "nohup", "builtin", "sudo", "env",
}  # fmt: skip
PIPES = {"|", "|&"}
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
DECLARE_WORDS = {"export", "declare", "typeset", "local", "readonly"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
# Commands that run a string argument, or a file, as code.
CODE_RUNNERS = SHELLS | {
    "eval", "ssh", "su", "watch", "parallel", "script", "source", ".", "xargs",
    "node", "ruby", "perl", "php", "osascript", "deno", "bun", "make", "just",
}  # fmt: skip
# Interpreters that take a program as an argument or on standard input.
INLINE_CODE = {"node", "ruby", "perl", "php", "deno", "bun"}
# Environment names that may sit directly before a push.
SAFE_ENV = {"GIT_TERMINAL_PROMPT", "NO_COLOR", "LC_ALL", "LANG", "TZ", "COLUMNS"}

# git options that may stand before the subcommand.
GLOBAL_BOOL = {"--no-pager", "-P", "-p", "--paginate", "--no-optional-locks"}
# Subcommands that leave the current branch, its upstream and the remotes alone.
SAFE_GIT = {
    "add", "commit", "status", "diff", "log", "show", "fetch", "rev-parse",
    "rev-list", "ls-files", "ls-remote", "ls-tree", "stash", "restore", "rm", "mv",
    "grep", "blame", "describe", "shortlog", "merge-base", "cat-file",
    "for-each-ref", "show-ref", "cherry-pick", "revert", "tag", "notes", "clean",
    "apply", "format-patch", "diff-tree", "name-rev", "reflog", "count-objects",
    "gc", "help", "version", "whatchanged", "range-diff", "check-ignore",
    "check-attr", "verify-commit", "verify-tag", "var", "show-branch", "cherry",
    "annotate", "archive", "fsck", "difftool",
    # These rewrite commits but leave the same branch checked out.
    "pull", "merge", "rebase", "reset", "am", "prune", "repack", "pack-refs",
    "maintenance", "update-index", "read-tree",
}  # fmt: skip
# Built-in subcommands that can change them. An unknown word may be an alias.
MOVING_GIT = {
    "checkout", "switch", "branch", "worktree", "symbolic-ref", "config",
    "remote", "bisect", "clone", "init", "update-ref", "submodule", "push",
    "filter-branch", "replace", "sparse-checkout", "lfs", "mergetool", "bundle",
    "svn",
}  # fmt: skip
CONFIG_READ_FLAGS = {"--get", "--get-all", "--get-regexp", "--list", "-l", "--get-urlmatch"}
BRANCH_EDIT_FLAGS = {
    "-d", "-D", "-m", "-M", "-c", "-C", "-f", "-u", "--delete", "--move", "--copy",
    "--force", "--set-upstream-to", "--unset-upstream", "--edit-description",
}  # fmt: skip

PUSH_LONG = {
    "--set-upstream", "--quiet", "--verbose", "--progress", "--no-progress",
    "--porcelain", "--atomic", "--dry-run", "--verify", "--ipv4", "--ipv6",
    "--thin", "--no-thin",
}  # fmt: skip
PUSH_SHORT = set("uqvn46")


class GateError(Exception):
    """The repository could not be read."""


class Repo:
    """Read-only questions to one repository."""

    def __init__(self, path: str) -> None:
        self.path = path

    def _git(self, *args: str) -> tuple[int, str]:
        env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")  # the push sees the same settings
        try:
            done = subprocess.run(
                ["git", "-C", self.path, *args],
                capture_output=True,
                text=True,
                timeout=GIT_TIMEOUT,
                env=env,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise GateError(f"git {args[0]} did not run") from exc
        return done.returncode, done.stdout.strip()

    def is_repo(self) -> bool:
        return self._git("rev-parse", "--git-dir")[0] == 0

    def branch(self) -> str | None:
        # The full name: --short prints `heads/main` when a tag is also called main.
        code, out = self._git("symbolic-ref", "-q", "HEAD")
        if code != 0 or not out.startswith("refs/heads/"):
            return None
        return out.removeprefix("refs/heads/")

    def has_branch(self, name: str) -> bool:
        return self._git("show-ref", "--verify", "--quiet", f"refs/heads/{name}")[0] == 0

    def has_tag(self, name: str) -> bool:
        return self._git("show-ref", "--verify", "--quiet", f"refs/tags/{name}")[0] == 0

    def remotes(self) -> list[str]:
        code, out = self._git("remote")
        if code != 0:
            raise GateError("git remote failed")
        return out.split()

    def config(self, key: str) -> str | None:
        """The setting's value (the last one when it has several), or None."""
        code, out = self._git("config", "--get-all", key)
        if code not in (0, 1):
            raise GateError(f"git config {key} failed")
        return out.splitlines()[-1] if code == 0 and out else ("" if code == 0 else None)

    def default_branch(self, remote: str) -> str | None:
        """The remote's default branch as this clone recorded it, or None."""
        prefix = f"refs/remotes/{remote}/"
        code, out = self._git("symbolic-ref", "-q", f"{prefix}HEAD")
        return out.removeprefix(prefix) if code == 0 and out.startswith(prefix) else None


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


def _drop_fd_number(out: list[str]) -> None:
    """Remove a file-descriptor number that sits directly before a redirection.

    In `git push origin x 2>&1` the `2` belongs to `>&`, not to the push.
    """
    n = len(out)
    while n > 0 and len(out[n - 1]) == 1 and out[n - 1].isdigit():
        n -= 1
    if n < len(out) and (n == 0 or out[n - 1][-1] in " \t;&|("):
        del out[n:]


HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|([^\s;&|()<>]+))")


def _flatten(text: str) -> tuple[str, list[str], list[tuple[str, bool]]]:
    """Lift command substitutions and here-documents out; newlines become `;`.

    Returns the flattened text, the lifted inner commands, and the
    here-document bodies, each with True when the shell expands it (its
    delimiter is unquoted). A here-string (`<<<`) becomes a plain word.
    """
    out: list[str] = []
    inner: list[str] = []
    docs: list[tuple[str, bool]] = []
    pending: list[tuple[str, bool, bool]] = []  # delimiter, strip tabs, expanded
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
            i += 1
            for delimiter, strip_tabs, expanded in pending:
                body: list[str] = []
                while i < len(text):
                    end = text.find("\n", i)
                    line = text[i:] if end < 0 else text[i:end]
                    i = len(text) if end < 0 else end + 1
                    if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                        break
                    body.append(line)
                docs.append(("\n".join(body), expanded))
            pending = []
            out.append(" ; ")
        elif two == "<<" and not in_double:
            if text[i : i + 3] == "<<<":
                out.append(" ")  # the here-string stays as a word of the command
                i += 3
                continue
            match = HEREDOC.match(text, i)
            if not match:
                raise ValueError("unreadable here-document")
            dash, single, double, bare = match.groups()
            quoted = single is not None or double is not None or "\\" in (bare or "")
            word = single if single is not None else double if double is not None else bare
            pending.append((word.replace("\\", ""), bool(dash), not quoted))
            out.append(" ")
            i = match.end()
        else:
            if ch in "<>" and not in_double:
                _drop_fd_number(out)
            out.append(ch)
            i += 1
    if in_double:
        raise ValueError("unterminated quote")
    return "".join(out), inner, docs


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


def _mentions_push(text: str) -> bool:
    """True when the text names git and, quoting aside, contains "push"."""
    if not GIT_WORD.search(text):
        return False
    return "push" in re.sub(r"\\\n|[\\'\"]", "", text)


def _is_git(word: str) -> bool:
    base = os.path.basename(word)
    if base in ("git", "git.exe"):
        return True
    return any(c in base for c in "*?[{") and any(c in base for c in "git")


def _dynamic(word: str, extra: str = "") -> bool:
    """True when the shell would rewrite the word before git sees it."""
    return SUBST in word or any(c in word for c in "$*?[{" + extra)


def _git_command(words: list[str]) -> tuple[list[str], str | None, list[str], str | None]:
    """Split the words after `git` into -C paths, subcommand, arguments and a problem."""
    dirs: list[str] = []
    i = 0
    while i < len(words) and words[i].startswith("-"):
        word = words[i]
        if word == "-C" and i + 1 < len(words):
            dirs.append(words[i + 1])
            i += 2
        elif word in GLOBAL_BOOL:
            i += 1
        else:
            return dirs, None, words[i:], f"git {word} comes before the subcommand"
    if i >= len(words):
        return dirs, None, [], None
    return dirs, words[i], words[i + 1 :], None


def _inline_only(args: list[str]) -> bool:
    """True when an interpreter runs a one-liner or standard input, not a file."""
    if any(a in ("-c", "-e") for a in args):
        return True
    files = [a for a in args if not a.startswith("-")]
    return not files or files[0] == "-" or args[0] == "-"


def _is_protected(name: str, default: str) -> bool:
    return name == default or any(fnmatch.fnmatchcase(name, p) for p in PROTECTED)


def _on(value: str | None) -> bool:
    """True when a git boolean setting is present and not switched off."""
    return value is not None and value.lower() not in ("false", "no", "off", "0")


# Inherited environment names that point git at another repository or config.
RISKY_GIT_ENV = {
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_NAMESPACE", "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY", "GIT_SSH_COMMAND", "GIT_SSH", "GIT_EXEC_PATH",
}  # fmt: skip


def _inherited_git_env() -> str | None:
    for name in sorted(os.environ):
        if name in RISKY_GIT_ENV or name.startswith("GIT_CONFIG"):
            return name
    return None


SHELL_VAR = re.compile(r"\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)\})")


class _State:
    """What earlier parts of the command did, in order."""

    def __init__(self, cwd: str | None) -> None:
        self.here = cwd
        self.cd_seen = False
        self.moved: str | None = None  # first thing that can change the branch
        self.created: set[str] = set()  # branches made earlier in the command
        self.tagged = False
        self.git_env = False
        self.settings_changed: str | None = None  # an earlier command changed git settings
        self.chain = 0  # counts runs of commands joined by `&&` or a pipe
        self.here_chain: int | None = None  # the cd is only sure inside this chain
        self.vars: dict[str, str] = {}  # shell variables set to a fixed value
        self.push_text = False  # a variable was given text that holds a push

    def change_dir(self, path: str | None, unconditional: bool) -> None:
        """Record a cd. It is sure everywhere only if it always runs and the target exists."""
        self.cd_seen = True
        self.here = path
        sure = path is not None and unconditional and os.path.isdir(path)
        self.here_chain = None if sure or path is None else self.chain

    def next_chain(self) -> None:
        """A `;`, `||`, `&` or newline: a cd that was only sure in its chain is now in doubt."""
        self.chain += 1
        if self.here_chain is not None:
            self.here, self.here_chain = None, None

    def expand(self, word: str) -> str:
        """Fill in `$NAME` and `${NAME}` for variables set earlier to a fixed value."""

        def value(match: re.Match[str]) -> str:
            return self.vars.get(match.group(1) or match.group(2), match.group(0))

        return SHELL_VAR.sub(value, word)


def _push_flags(args: list[str]) -> tuple[list[str], str | None]:
    """Positional words of a push, or a reason to ask about a flag."""
    positional: list[str] = []
    flags_done = False
    for arg in args:
        if flags_done or not arg.startswith("-") or arg == "-":
            positional.append(arg)
        elif arg == "--":
            flags_done = True
        elif arg.startswith("--"):
            if arg not in PUSH_LONG:
                return positional, f"push flag {arg.partition('=')[0]}"
        elif not set(arg[1:]) <= PUSH_SHORT:
            return positional, f"push flag {arg}"
    return positional, None


def _current_branch(repo: Repo, state: _State, grouped: bool) -> tuple[str | None, str | None]:
    """The branch a push without a named source would send, or a reason to ask."""
    if state.moved:
        return None, (
            f"the branch can change before the push ({state.moved}); "
            "name the branch in the push"
        )
    if grouped and state.cd_seen:
        return None, "the push runs after a cd inside a group; name the branch in the push"
    branch = repo.branch()
    if branch is None:
        return None, "HEAD is detached, so the push has no branch to send"
    return branch, None


def _repo_path(state: _State, dirs: list[str], grouped: bool) -> tuple[str | None, str | None]:
    """The directory a git command runs in, or a reason it cannot be known."""
    path = state.here
    for d in dirs:
        d = state.expand(d)
        if _dynamic(d):
            return None, "the -C path is not a fixed path"
        d = os.path.expanduser(d)
        path = d if os.path.isabs(d) else (os.path.join(path, d) if path else None)
    if path is None:
        return None, "cannot tell which repository the push runs in (a cd that may not run?)"
    first = os.path.expanduser(state.expand(dirs[0])) if dirs else ""
    if grouped and state.cd_seen and not os.path.isabs(first):
        return None, "the push runs after a cd inside a group; use git -C with a full path"
    return path, None


def _check_push(
    direct: list[str],
    dirs: list[str],
    args: list[str],
    state: _State,
    grouped: bool,
    open_repo: type[Repo],
) -> str | None:
    """Reason to ask for one `git push`, or None when it is a plain branch push."""
    for assignment in direct:
        name = assignment.partition("=")[0]
        if name not in SAFE_ENV:
            return f"{name} is set for the push"
    if state.git_env:
        return "a GIT_ variable is set in the command"
    inherited = _inherited_git_env()
    if inherited:
        return f"{inherited} is set in the session"
    if state.settings_changed:
        return f"{state.settings_changed} can change git settings before the push"
    path, reason = _repo_path(state, dirs, grouped)
    if reason:
        return reason
    assert path is not None
    positional, reason = _push_flags(args)
    if reason:
        return reason
    if any(_dynamic(p, "~^") for p in positional):
        return "the remote or branch is not a fixed name"
    repo = open_repo(path)
    if not repo.is_repo():
        return f"{path} is not a git repository"
    # Settings that make a push send more than the branch it names.
    if _on(repo.config("push.followTags")):
        return "push.followTags sends tags with the branch"
    submodules = repo.config("push.recurseSubmodules")
    if submodules is None and _on(repo.config("submodule.recurse")):
        return "submodule.recurse also pushes submodules"
    if submodules and submodules.lower() not in ("no", "false", "off", "check"):
        return "push.recurseSubmodules also pushes submodules"
    remote = positional[0] if positional else None
    specs = positional[1:]
    branch: str | None = None
    if remote is None or not specs or any(spec in ("HEAD", "@") for spec in specs):
        branch, reason = _current_branch(repo, state, grouped)
        if reason:
            return reason
    if remote is None:
        remote = (
            repo.config(f"branch.{branch}.pushRemote")
            or repo.config("remote.pushDefault")
            or repo.config(f"branch.{branch}.remote")
            or "origin"
        )
    if remote not in repo.remotes():
        return f"{remote} is not a configured remote"
    if _on(repo.config(f"remote.{remote}.mirror")):
        return f"remote.{remote}.mirror sends every ref"
    if repo.config(f"remote.{remote}.push") is not None:
        return f"remote.{remote}.push changes what a push sends"
    if repo.config(f"remote.{remote}.pushurl") is not None:
        # The recorded default branch describes the fetch URL, not this one.
        return f"remote.{remote}.pushurl sends the push to another address"
    default = repo.default_branch(remote)
    if default is None:
        return (
            f"the default branch of {remote} is not recorded in this clone "
            f"(fix: git remote set-head {remote} --auto)"
        )
    targets: list[str] = []
    if not specs:
        assert branch is not None
        mode = repo.config("push.default") or "simple"
        if mode in ("simple", "current"):
            targets.append(branch)
        elif mode in ("upstream", "tracking"):
            merge = repo.config(f"branch.{branch}.merge")
            if not merge:
                return "push.default is upstream and the branch has no upstream"
            targets.append(merge.removeprefix("refs/heads/"))
        else:
            return f"push.default is {mode}"
    for spec in specs:
        if spec == "tag":
            return "pushes a tag"
        if spec.startswith("+"):
            return f"{spec} is a force push"
        src, colon, dst = spec.partition(":")
        if colon and not src:
            return f"{spec} deletes a remote branch"
        if colon and not dst:
            return f"{spec} has no destination"
        if src in ("HEAD", "@"):
            if not colon:
                assert branch is not None
                dst = branch
        else:
            if src.startswith("refs/") and not src.startswith("refs/heads/"):
                return f"{src} is not a branch"
            name = src.removeprefix("refs/heads/")
            made_here = name in state.created
            if repo.has_tag(name) or (made_here and state.tagged):
                return f"{name} can be a tag"
            if not (repo.has_branch(name) or made_here):
                return f"{name} is not a local branch (a tag or a commit?)"
            if not colon:
                dst = name
        if dst.startswith("refs/heads/"):
            dst = dst.removeprefix("refs/heads/")
        elif dst.startswith(("refs/", "heads/", "tags/", "remotes/")) or dst in ("HEAD", "@"):
            # git resolves `heads/main` to refs/heads/main; only the full spelling is read here.
            return f"{dst} is not a plain branch name"
        elif repo.has_tag(dst):
            # git matches a short name against the remote's refs, tags included.
            return f"{dst} is also a tag; write refs/heads/{dst}"
        targets.append(dst)
    for target in targets:
        if _is_protected(target, default):
            return f"pushes to {target}"
    return None


def _note_git(sub: str, args: list[str], state: _State) -> None:
    """Record what a git command other than push does."""
    flags = [a for a in args if a.startswith("-")]
    words = [a for a in args if not a.startswith("-")]
    if sub == "tag":
        state.tagged = True
        return
    # `git rebase <upstream> <branch>` and `git stash branch <name>` check out a branch.
    checks_out = (sub == "rebase" and len(words) >= 2) or (sub == "stash" and words[:1] == ["branch"])
    if sub in SAFE_GIT and not checks_out:
        return
    if sub == "branch":
        # `--set-upstream-to=origin/main` carries its value in the same word.
        edits = BRANCH_EDIT_FLAGS & {f.partition("=")[0] for f in flags}
        if not edits and not words:
            return  # a listing
        if not edits:
            state.created.add(words[0])
            return
    elif sub in ("checkout", "switch"):
        for flag in ("-b", "-B", "-c", "-C", "--create", "--force-create"):
            if flag in args and args.index(flag) + 1 < len(args):
                state.created.add(args[args.index(flag) + 1])
    elif sub == "remote" and (not words or words[0] in ("show", "get-url")):
        return
    elif sub == "config" and CONFIG_READ_FLAGS & set(flags):
        return
    if sub in ("config", "remote", "submodule") or sub not in MOVING_GIT | SAFE_GIT:
        state.settings_changed = state.settings_changed or f"git {sub}"
    state.moved = state.moved or f"git {sub}"


def _note_inner(text: str, state: _State) -> None:
    """Record git commands inside a command substitution: `x=$(git switch main)`.

    Their place in the order of the command is not tracked, so they count as
    having run before every push.
    """
    if not GIT_WORD.search(text):
        return
    unreadable = "a git command inside a substitution"
    try:
        flat, deeper, _ = _flatten(text)
        segments = _segments(flat)
    except ValueError:
        state.moved = state.moved or unreadable
        state.settings_changed = state.settings_changed or unreadable
        return
    for sub_text in deeper:
        _note_inner(sub_text, state)
    for _op, words in segments:
        k = 0
        while k < len(words) and (ASSIGNMENT.match(words[k]) or words[k] in PREFIX_WORDS):
            k += 1
        rest = words[k:]
        if not rest:
            continue
        if _is_git(rest[0]):
            _dirs, sub, args, problem = _git_command(rest[1:])
            if problem or sub is None or _dynamic(sub) or sub not in SAFE_GIT | MOVING_GIT:
                state.moved = state.moved or unreadable
                state.settings_changed = state.settings_changed or unreadable
            else:
                _note_git(sub, args, state)
        elif any(_is_git(w) for w in rest[1:]) or os.path.basename(rest[0]) in CODE_RUNNERS:
            state.moved = state.moved or unreadable
            state.settings_changed = state.settings_changed or unreadable


def decide(command: str, cwd: str | None, open_repo: type[Repo] = Repo) -> str | None:
    """Return a reason to ask, or None when the command holds no risky push."""
    if not GIT_WORD.search(command):
        return None
    # An alias can push without the word "push" in the command, so every
    # command that names git is read; most reasons below still need the word.
    has_push = _mentions_push(command)
    try:
        flat, inner, docs = _flatten(command)
        segments = _segments(flat)
    except ValueError as exc:
        return f"could not parse a command that mentions git push ({exc})" if has_push else None
    if any(_mentions_push(x) for x in inner):
        return "a push inside a command substitution"
    # A here-document is input for a command, not shell text, unless the shell
    # expands it or the command that reads it runs code.
    doc_push = any(_mentions_push(body) for body, _ in docs)
    for body, expanded in docs:
        if expanded and _mentions_push(body) and ("$(" in body or "`" in body):
            return "a push inside a here-document that the shell expands"
    doc_git = any(GIT_WORD.search(body) for body, _ in docs)
    grouped = any("(" in op or ")" in op for op, _ in segments)
    state = _State(cwd)
    for text in inner:
        _note_inner(text, state)
    for index, (op, words) in enumerate(segments):
        if op not in ("&&", "|", "|&"):
            state.next_chain()
        following = segments[index + 1][0] if index + 1 < len(segments) else ""
        piped = op in PIPES or following in PIPES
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
            if any(w.startswith("GIT_") for w in direct + rest[1:]):
                state.git_env = True
            for word in direct + [w for w in rest[1:] if ASSIGNMENT.match(w)]:
                var, _, value = word.partition("=")
                if _mentions_push(value):
                    state.push_text = True
                if _dynamic(value) or grouped:
                    state.vars.pop(var, None)
                else:
                    state.vars[var] = value
            continue
        name = os.path.basename(rest[0])
        if name == "cd":
            target = [state.expand(w) for w in rest[1:] if not w.startswith("-") or w == "-"]
            path: str | None = None
            if len(target) == 1 and target[0] != "-" and not _dynamic(target[0]):
                path = os.path.expanduser(target[0])
                if not os.path.isabs(path):
                    path = os.path.normpath(os.path.join(state.here, path)) if state.here else None
            # A cd that is part of a pipeline runs in its own process (in zsh
            # the last part does not), so the directory after it is unknown.
            state.change_dir(None if piped else path, unconditional=op in ("", ";") and k == 0)
            continue
        if name in ("pushd", "popd"):
            state.change_dir(None, unconditional=False)
            continue
        if _is_git(rest[0]):
            dirs, sub, args, problem = _git_command(rest[1:])
            if sub is not None and _dynamic(sub):
                if has_push:
                    return "the git subcommand is not a fixed word"
                sub = None
            if problem or sub is None:
                if any("push" in w for w in rest[1:]):
                    return problem or "git push without a readable subcommand"
                state.moved = state.moved or "a git command the gate cannot read"
                state.settings_changed = state.settings_changed or "a git command the gate cannot read"
                continue
            hops = 0
            while sub not in SAFE_GIT | MOVING_GIT:
                # Not a built-in the gate knows: it can be an alias, also for push.
                where, _ = _repo_path(state, dirs, grouped)
                alias = open_repo(where or os.path.expanduser("~")).config(f"alias.{sub}")
                if not alias:
                    break
                if alias.startswith("!"):
                    if "push" in alias:
                        return f"git {sub} is an alias that runs a push"
                    break
                hops += 1
                try:
                    expansion = shlex.split(alias)
                except ValueError:
                    expansion = []
                if not expansion or expansion[0].startswith("-") or hops > 5:
                    return f"git {sub} is an alias the gate cannot follow"
                sub, args = expansion[0], expansion[1:] + args
            if sub == "push":
                reason = _check_push(direct, dirs, args, state, grouped, open_repo)
                if reason:
                    return reason
            else:
                # `git submodule foreach git push origin main`, `git bisect run git push`.
                for n, word in enumerate(args):
                    if _is_git(word) and any("push" in w for w in args[n + 1 :]):
                        return f"a push run through git {sub}"
                if sub in ("submodule", "bisect") and any(_mentions_push(w) for w in args):
                    return f"a push inside text run by git {sub}"
                _note_git(sub, args, state)
            continue
        for n, word in enumerate(rest[1:], start=1):
            if _is_git(word) and any("push" in w for w in rest[n + 1 :]):
                return f"a push run through {name}"
        if _dynamic(rest[0]):
            # `$(which git) push`, `$GIT push`, or `$CMD` where CMD holds "git push ...".
            if state.push_text or any("push" in w for w in rest[1:]):
                return "a push whose command word is not a fixed word"
            state.moved = state.moved or "a command the gate cannot read"
            continue
        runs_code = name in CODE_RUNNERS or name.startswith("python")
        if runs_code and any(_mentions_push(state.expand(w)) for w in rest[1:]):
            return f"a push inside text run by {name}"
        if runs_code and state.push_text and any(_dynamic(w) for w in rest[1:]):
            return f"a variable holds a push and {name} runs a variable"
        if runs_code and doc_push:
            return f"a push inside a here-document, and the command runs {name}"
        inline = name in INLINE_CODE or name.startswith("python")
        if inline and _inline_only(rest[1:]):
            # A one-liner or a program on stdin: it moves the branch only if it uses git.
            if doc_git or any(GIT_WORD.search(w) for w in rest[1:]):
                state.moved = state.moved or name
        elif runs_code or "/" in rest[0] or name.endswith(".sh"):
            state.moved = state.moved or name
        elif name == "gh" and "checkout" in rest:
            state.moved = state.moved or "gh checkout"
    return None


def _ask(reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": f"git push gate: {reason}",
                }
            }
        )
    )


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except ValueError:
        if _mentions_push(raw):
            _ask("could not read the hook input")
        return 0
    if not isinstance(payload, dict) or payload.get("tool_name") != "Bash":
        return 0
    command = (payload.get("tool_input") or {}).get("command") or ""
    if not isinstance(command, str):
        return 0
    cwd = payload.get("cwd")
    try:
        reason = decide(command, cwd if isinstance(cwd, str) and cwd else None)
    except Exception as exc:  # noqa: BLE001 - fail closed on any gate bug
        reason = f"the gate failed ({type(exc).__name__})" if _mentions_push(command) else None
    if reason:
        _ask(reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
