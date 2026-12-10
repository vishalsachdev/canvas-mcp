"""Tests for scripts/git_push_gate.py, the PreToolUse hook that gates `git push`.

Each case states the command an agent would type and whether the hook must ask.
The fake repository answers the questions the hook puts to git; the last block
runs the hook against a real repository, so the fake cannot drift from git.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "git_push_gate.py"
spec = importlib.util.spec_from_file_location("git_push_gate", SCRIPT)
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

REPO = "/work/repo"
# The hook reads POSIX paths; these cases follow a cd or a -C path (CI also runs on Windows).
posix_paths = pytest.mark.skipif(os.name == "nt", reason="the hook reads POSIX paths")


class FakeRepo:
    """A repository on branch `feature`, with `main` as the remote's default."""

    branch_name: str | None = "feature"
    branches = {"feature", "main", "other"}
    tags = {"v1.2.0"}
    remote_names = ["origin"]
    settings: dict[str, str] = {}
    defaults: dict[str, str] = {"origin": "main"}
    known_paths = {REPO, "/work/other"}

    def __init__(self, path: str) -> None:
        self.path = path

    def is_repo(self) -> bool:
        return self.path in self.known_paths

    def branch(self) -> str | None:
        return self.branch_name

    def has_branch(self, name: str) -> bool:
        return name in self.branches

    def has_tag(self, name: str) -> bool:
        return name in self.tags

    def remotes(self) -> list[str]:
        return list(self.remote_names)

    def config(self, key: str) -> str | None:
        return self.settings.get(key)

    def default_branch(self, remote: str) -> str | None:
        return self.defaults.get(remote)


def variant(**changes: object) -> type[FakeRepo]:
    return type("Variant", (FakeRepo,), changes)


def decide(command: str, repo: type[FakeRepo] = FakeRepo, cwd: str | None = REPO) -> str | None:
    return gate.decide(command, cwd, repo)


# --- pushes that must run without a prompt ---------------------------------------

ALLOWED = [
    "git push",
    "git push origin",
    "git push origin feature",
    "git push -u origin feature",
    "git push --set-upstream origin feature",
    "git push -q -u origin feature 2>&1 | tail -2",
    "git push origin HEAD",
    "git push origin HEAD:feature",
    "git push origin HEAD:refs/heads/feature",
    "git push origin feature:feature",
    "git push origin other",
    "git push --dry-run origin feature",
    "git -C /work/other push -u origin feature",
    pytest.param("cd /work/other && git push -u origin feature", marks=posix_paths),
    "git add -A && git commit -q -m 'fix the push gate' && git push",
    "git status; git push origin feature",
    "git checkout -b fix/new && git push -u origin fix/new",
    "git switch -c fix/new && git commit -m x && git push -u origin fix/new",
    "pytest -q && git push origin feature",
    "git pull --rebase -q && git push",
    "git merge other && git push",
    "git rebase origin/main && git push",
    "git stash && git pull -q --rebase && git stash pop && git push",
    "python3 -c 'print(1)' && git push",
    "python3 - <<'EOF'\nopen('notes.md','a').write(\"it's (done\\n\")\nEOF\ngit add -A && git commit -q -m notes && git push",
    "cat > notes.md <<'EOF'\nRun git push after the review. Don't skip (it).\nEOF\ngit push origin feature",
    "git commit -q -F - <<'EOF'\nExplain when git push asks\n\nIt's on main.\nEOF\ngit push origin feature",
    "GIT_TERMINAL_PROMPT=0 git push origin feature",
    "git push origin feature && gh pr create --title 'push gate' --body 'adds git push gate'",
]


@pytest.mark.parametrize("command", ALLOWED)
def test_plain_branch_push_runs(command: str) -> None:
    assert decide(command) is None


# --- commands that are not a push --------------------------------------------------

NOT_A_PUSH = [
    "git status",
    "git stash push -m wip",
    "git commit -m 'explain git push rules'",
    "git log --grep push",
    "echo 'run git push later'",
    "gh pr create --title 'x' --body 'then git push'",
    "ls .git && echo push",
    "npm run push-assets",
]


@pytest.mark.parametrize("command", NOT_A_PUSH)
def test_other_commands_are_left_alone(command: str) -> None:
    assert decide(command) is None


# --- pushes that must ask ----------------------------------------------------------

ASKS = [
    # protected destinations
    ("git push origin main", "pushes to main"),
    ("git push origin HEAD:main", "pushes to main"),
    ("git push origin feature:main", "pushes to main"),
    ("git push origin feature:refs/heads/main", "pushes to main"),
    ("git push origin feature other:staging", "pushes to staging"),
    ("git push origin feature:release/1.2", "pushes to release/1.2"),
    ("git push origin feature:gh-pages", "pushes to gh-pages"),
    # force, delete, tags, bulk
    ("git push -f origin feature", "flag"),
    ("git push --force origin feature", "flag"),
    ("git push --force-with-lease origin feature", "flag"),
    ("git push -uf origin feature", "flag"),
    ("git push origin +feature", "force"),
    ("git push origin :feature", "deletes"),
    ("git push --delete origin feature", "flag"),
    ("git push -d origin feature", "flag"),
    ("git push --tags", "flag"),
    ("git push --follow-tags origin feature", "flag"),
    ("git push origin v1.2.0", "tag"),
    ("git push origin tag v1.2.0", "tag"),
    ("git push origin refs/tags/v1.2.0", "not a branch"),
    ("git push origin feature:refs/tags/v9", "not a plain branch name"),
    ("git push --all", "flag"),
    ("git push --mirror", "flag"),
    ("git push --no-verify origin feature", "flag"),
    ("git push -o ci.skip origin feature", "flag"),
    ("git push --repo=origin", "flag"),
    # destinations the hook cannot name
    ("git push https://github.com/someone/else.git feature", "not a configured remote"),
    ("git push upstream feature", "not a configured remote"),
    ("git push origin abc1234:feature", "not a local branch"),
    ("git push origin nosuch", "not a local branch"),
    ("git push origin $BRANCH", "not a fixed name"),
    ("git push origin $(git branch --show-current)", "not a fixed name"),
    ("git push origin 'feat*'", "not a fixed name"),
    ("git push origin HEAD~1:feature", "not a fixed name"),
    ("git push origin feature:", "no destination"),
    ("git push origin feature:HEAD", "not a plain branch name"),
    ("git push origin feature:heads/main", "not a plain branch name"),
    ("git push origin feature:tags/v9", "not a plain branch name"),
    ("git push origin heads/main", "not a local branch"),
    # git options and environment that redirect the push
    ("git -c push.default=upstream push", "before the subcommand"),
    ("git --git-dir=/x/.git push origin feature", "before the subcommand"),
    ("GIT_DIR=/x/.git git push origin feature", "GIT_DIR"),
    ("export GIT_DIR=/x/.git; git push origin feature", "GIT_"),
    ("git -C $WHERE push origin feature", "-C path"),
    ("git -C /not/a/repo push origin feature", "not a git repository"),
    # wrappers and code runners
    ("echo feature | xargs git push origin", "through xargs"),
    ("find . -name x -exec git push origin main \\;", "through find"),
    ("bash -c 'git push origin main'", "run by bash"),
    ("sh -c \"git push\"", "run by sh"),
    ("eval 'git push origin main'", "run by eval"),
    ("python3 -c \"import os; os.system('git push origin main')\"", "run by python3"),
    ("ssh host 'cd repo && git push'", "run by ssh"),
    ("timeout 30 git push origin main", "through timeout"),
    ("git $SUB origin main # push", "not a fixed word"),
    ("git pu'sh' origin main", "pushes to main"),
    ("git push origin main 2>&1 | tail -1", "pushes to main"),
    ("git push 'unterminated", "could not parse"),
    # here-documents and here-strings
    ("bash <<'EOF'\ngit push origin main\nEOF", "here-document"),
    ("bash -s <<EOF\ngit push\nEOF", "here-document"),
    ("python3 - <<'EOF'\nimport subprocess\nsubprocess.run(['git','push','origin','main'])\nEOF", "here-document"),
    ("cat <<EOF\n$(git push origin main)\nEOF", "here-document that the shell expands"),
    ("bash <<< 'git push origin main'", "run by bash"),
    ("cat <<EOF | bash\ngit push origin main\nEOF", "here-document"),
]


@pytest.mark.parametrize("command,expected", ASKS)
def test_risky_push_asks(command: str, expected: str) -> None:
    reason = decide(command)
    assert reason is not None, command
    assert expected in reason, reason


# --- pushes whose destination comes from the repository ----------------------------

def test_push_from_main_asks() -> None:
    on_main = variant(branch_name="main")
    for command in ("git push", "git push origin", "git push origin HEAD", "git push -u origin HEAD"):
        assert "pushes to main" in (decide(command, on_main) or ""), command


def test_push_from_the_remote_default_branch_asks() -> None:
    odd_default = variant(branch_name="live", branches={"live"}, defaults={"origin": "live"})
    assert "pushes to live" in (decide("git push", odd_default) or "")
    assert "pushes to live" in (decide("git push origin live", odd_default) or "")


def test_detached_head_asks() -> None:
    assert "detached" in (decide("git push", variant(branch_name=None)) or "")


def test_push_default_upstream_uses_the_upstream_branch() -> None:
    to_main = variant(settings={"push.default": "upstream", "branch.feature.merge": "refs/heads/main"})
    assert "pushes to main" in (decide("git push", to_main) or "")
    to_same = variant(settings={"push.default": "upstream", "branch.feature.merge": "refs/heads/feature"})
    assert decide("git push", to_same) is None
    no_upstream = variant(settings={"push.default": "upstream"})
    assert "no upstream" in (decide("git push", no_upstream) or "")


def test_push_default_matching_asks() -> None:
    assert "matching" in (decide("git push", variant(settings={"push.default": "matching"})) or "")


def test_settings_that_widen_a_push_ask() -> None:
    mapping = variant(settings={"remote.origin.push": "refs/heads/*:refs/heads/*"})
    assert "remote.origin.push" in (decide("git push origin feature", mapping) or "")
    mirror = variant(settings={"remote.origin.mirror": "true"})
    assert "remote.origin.mirror" in (decide("git push origin feature", mirror) or "")
    assert decide("git push origin feature", variant(settings={"remote.origin.mirror": "false"})) is None
    # A setting on another remote does not touch this push.
    other = variant(
        remote_names=["origin", "backup"],
        settings={"remote.backup.push": "refs/heads/*:refs/heads/*", "remote.backup.mirror": "true"},
    )
    assert decide("git push origin feature", other) is None
    tags = variant(settings={"push.followTags": "true"})
    assert "followTags" in (decide("git push origin feature", tags) or "")
    assert decide("git push origin feature", variant(settings={"push.followTags": "false"})) is None
    pushurl = variant(settings={"remote.origin.pushurl": "https://example.invalid/other.git"})
    assert "pushurl" in (decide("git push origin feature", pushurl) or "")
    submodules = variant(settings={"push.recurseSubmodules": "on-demand"})
    assert "recurseSubmodules" in (decide("git push origin feature", submodules) or "")


def test_unknown_default_branch_asks() -> None:
    second = variant(remote_names=["origin", "fork"])
    assert "default branch of fork" in (decide("git push fork feature", second) or "")
    assert decide("git push origin feature", second) is None


def test_omitted_remote_is_resolved_like_git_does() -> None:
    url = variant(settings={"branch.feature.pushRemote": "https://example.invalid/x.git"})
    assert "not a configured remote" in (decide("git push", url) or "")
    fallback = variant(settings={"remote.pushDefault": "elsewhere"})
    assert "elsewhere is not a configured remote" in (decide("git push", fallback) or "")
    fork = variant(
        remote_names=["origin", "fork"],
        defaults={"origin": "main", "fork": "feature"},
        settings={"branch.feature.remote": "fork"},
    )
    assert "pushes to feature" in (decide("git push", fork) or "")


def test_inherited_git_environment_asks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_DIR", "/elsewhere/.git")
    assert "GIT_DIR is set in the session" in (decide("git push origin feature") or "")
    monkeypatch.delenv("GIT_DIR")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    assert "GIT_CONFIG_COUNT" in (decide("git push origin feature") or "")


def test_named_branch_that_is_also_a_tag_asks() -> None:
    both = variant(tags={"feature"})
    assert "tag" in (decide("git push origin feature", both) or "")


# --- earlier parts of the same command ----------------------------------------------

BRANCH_CAN_CHANGE = [
    "git checkout main && git push",
    "git switch main; git push origin",
    "git checkout main && git push origin HEAD",
    "git branch -m main && git push",
    "./release.sh && git push",
    "bash tools/sync.sh; git push",
    "make release && git push",
    "gh pr checkout 12 && git push",
    "git rebase other main && git push",
    "git branch --set-upstream-to=origin/main && git push",
    "git branch -u origin/main && git push",
    "git rebase --onto other feature main; git push",
    "git stash branch main && git push",
    "python3 tools/release.py && git push",
    "python3 -c \"import os; os.system('git checkout main')\" && git push",
    "python3 - <<'EOF'\nimport os\nos.system('git checkout main')\nEOF\ngit push",
]


@pytest.mark.parametrize("command", BRANCH_CAN_CHANGE)
def test_implicit_push_after_a_branch_change_asks(command: str) -> None:
    assert "name the branch" in (decide(command) or ""), command


def test_explicit_push_after_a_branch_change_runs() -> None:
    assert decide("git checkout other && git push -u origin other") is None
    assert "pushes to main" in (decide("git checkout main && git push origin main") or "")


def test_new_branch_must_be_created_in_the_same_command() -> None:
    assert decide("git branch fix/a && git push origin fix/a") is None
    assert "not a local branch" in (decide("git push origin fix/a") or "")


def test_new_name_after_a_tag_command_asks() -> None:
    reason = decide("git checkout -b v2 && git tag v2 && git push origin v2")
    assert "tag" in (reason or "")


@posix_paths
def test_alias_is_followed_even_without_the_word_push() -> None:
    aliased = variant(settings={"alias.p": "push", "alias.pm": "push origin main", "alias.up": "!git push origin main"})
    assert "pushes to main" in (decide("git p origin main", aliased) or "")
    assert "pushes to main" in (decide("git pm", aliased) or "")
    assert "flag" in (decide("git p --force origin feature", aliased) or "")
    assert "alias that runs a push" in (decide("git up", aliased) or "")
    assert decide("git p origin feature", aliased) is None
    assert decide("git -C /work/other p -u origin feature", aliased, cwd=None) is None
    chained = variant(settings={"alias.a": "b", "alias.b": "c --quiet", "alias.c": "push origin main"})
    assert "pushes to main" in (decide("git a", chained) or "")
    loop = variant(settings={"alias.a": "b", "alias.b": "a"})
    assert "cannot follow" in (decide("git a", loop) or "")
    # Without an alias an unknown subcommand is not a push.
    assert decide("git p origin main") is None


def test_settings_changed_earlier_in_the_command_ask() -> None:
    for command in (
        "git config push.followTags true && git push origin feature",
        "git remote set-url origin https://example.invalid/x.git; git push origin feature",
        "git remote add fork https://example.invalid/x.git && git push fork feature",
        "git -c x=y status; git push origin feature",
        "git config push.default upstream && git push",
        "git remote set-url origin https://x && git push",
        "git lg && git push",
    ):
        assert "can change git settings" in (decide(command) or ""), command
    assert decide("git config --get remote.origin.url && git push origin feature") is None
    assert decide("git remote -v; git push origin feature") is None


def test_destination_that_is_also_a_tag_asks() -> None:
    assert "also a tag" in (decide("git push origin feature:v1.2.0") or "")
    assert "also a tag" in (decide("git push origin HEAD:v1.2.0") or "")
    assert decide("git push origin HEAD:refs/heads/v1.2.0") is None


def test_submodule_recurse_fallback_asks() -> None:
    recurse = variant(settings={"submodule.recurse": "true"})
    assert "submodule.recurse" in (decide("git push origin feature", recurse) or "")
    off = variant(settings={"submodule.recurse": "true", "push.recurseSubmodules": "no"})
    assert decide("git push origin feature", off) is None


@posix_paths
def test_cd_that_may_not_run_asks(tmp_path: Path) -> None:
    there = variant(known_paths={REPO, str(tmp_path)})
    # The push runs only if the cd did: same `&&` chain.
    assert decide(f"cd {tmp_path} && git push origin feature", there) is None
    assert decide("cd /work/other && git status && git push origin feature") is None
    # An unconditional cd into a directory that exists.
    assert decide(f"cd {tmp_path}; git push origin feature", there) is None
    # The cd can be skipped or fail while the push still runs.
    for command in (
        f"test -d x && cd {tmp_path}; git push origin feature",
        f"false || cd {tmp_path}; git push origin feature",
        "cd /work/missing; git push origin feature",
        "cd /work/other && git status; git push origin feature",
    ):
        assert "which repository" in (decide(command, there) or ""), command
    # A cd inside a pipeline does not move the commands after it.
    for command in (
        f"cd {tmp_path} | git push origin feature",
        f"echo x | cd {tmp_path}; git push origin feature",
        f"cd {tmp_path} | cat && git push origin feature",
    ):
        assert "which repository" in (decide(command, there) or ""), command
    # A full -C path does not depend on the cd.
    assert decide("cd /work/missing; git -C /work/repo push origin feature") is None


@posix_paths
def test_cd_decides_the_repository() -> None:
    assert decide("cd /work/other && git push origin feature") is None
    assert "not a git repository" in (decide("cd /tmp && git push origin feature") or "")
    assert "which repository" in (decide("cd $SOMEWHERE && git push origin feature") or "")
    assert "which repository" in (decide("git push origin feature", cwd=None) or "")
    assert decide("git -C /work/repo push origin feature", cwd=None) is None


@posix_paths
def test_variable_with_a_fixed_path_is_followed() -> None:
    assert decide("W=/work/other; git -C $W push -q -u origin feature", cwd=None) is None
    assert decide("W=/work/other; cd \"${W}\" && git push origin feature", cwd=None) is None
    assert "not a git repository" in (decide("W=/tmp; git -C $W push origin feature") or "")
    # A value the hook cannot read, or a variable set inside a group, is not followed.
    assert "-C path" in (decide("W=$(pwd); git -C $W push origin feature") or "")
    assert "-C path" in (decide("W=/work/other; W=$X; git -C $W push origin feature") or "")
    assert "-C path" in (decide("(W=/work/other); git -C $W push origin feature") or "")
    # A one-command assignment does not last.
    assert "-C path" in (decide("W=/work/other true; git -C $W push origin feature") or "")


def test_git_command_inside_a_substitution_counts() -> None:
    assert "name the branch" in (decide("status=$(git switch main 2>&1); git push") or "")
    assert "name the branch" in (decide("git push; x=`git checkout main`") or "")
    assert "can change git settings" in (
        decide("x=$(git remote set-url origin https://example.invalid/x.git); git push origin feature") or ""
    )
    # A read inside a substitution changes nothing.
    assert decide("b=$(git rev-parse --abbrev-ref HEAD); echo $b; git push") is None
    assert decide("n=$(git status --porcelain | wc -l); git push origin feature") is None


def test_push_run_by_another_git_command_asks() -> None:
    assert "through git submodule" in (decide("git submodule foreach git push origin main") or "")
    assert "run by git submodule" in (decide("git submodule foreach 'git push origin main'") or "")
    assert "through git bisect" in (decide("git bisect run git push origin main") or "")


def test_command_word_that_is_not_fixed_asks() -> None:
    assert "not a fixed word" in (decide("$(which git) push origin main") or "")
    assert "not a fixed word" in (decide("`which git` push origin main") or "")
    assert "not a fixed word" in (decide("G=git; $G push origin main") or "")
    assert "not a fixed word" in (decide("c='git push origin main'; $c") or "")
    # A variable command with no push in sight is left alone.
    assert decide("$EDITOR notes.md; git status") is None


def test_push_text_in_a_variable_run_by_eval_asks() -> None:
    assert "run by eval" in (decide("c='git push origin main'; eval $c") or "")
    assert "run by bash" in (decide("c='git push origin main'; bash -c \"$c\"") or "")
    assert "runs a variable" in (decide("c='git push origin main'; d=$c; eval $d") or "")
    assert decide("m='explain git push'; echo $m; git push origin feature") is None


def test_cd_inside_a_group_asks() -> None:
    reason = decide("(cd /work/other && git status) && git push origin feature")
    assert "inside a group" in (reason or "")


def test_file_descriptor_number_is_not_a_refspec() -> None:
    assert decide("git push origin feature 2>/dev/null") is None
    assert decide("git push 2>&1") is None
    # A separate word before the redirection is still a refspec.
    assert "not a local branch" in (decide("git push origin 2 >out.txt") or "")


# --- the hook as Claude Code runs it ---------------------------------------------------

def run_hook(payload: object) -> str:
    done = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=payload if isinstance(payload, str) else json.dumps(payload),
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def real_repo(tmp_path: Path) -> Path:
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    git(repo, "commit", "-q", "--allow-empty", "-m", "first")
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "-q", "-u", "origin", "main")
    git(repo, "remote", "set-head", "origin", "main")
    git(repo, "tag", "v1.0.0")
    git(repo, "checkout", "-q", "-b", "feature")
    return repo


def bash(command: str, cwd: Path) -> dict[str, object]:
    return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}


def test_hook_on_a_real_repository(real_repo: Path) -> None:
    assert run_hook(bash("git push -u origin feature", real_repo)) == ""
    assert run_hook(bash("git push", real_repo)) == ""
    for command, expected in [
        ("git push origin main", "pushes to main"),
        ("git push origin feature:main", "pushes to main"),
        ("git push origin v1.0.0", "tag"),
        ("git push --force origin feature", "flag"),
        ("git push elsewhere feature", "not a configured remote"),
    ]:
        out = json.loads(run_hook(bash(command, real_repo)))["hookSpecificOutput"]
        assert out["permissionDecision"] == "ask", command
        assert expected in out["permissionDecisionReason"], out


def test_hook_reads_the_branch_from_the_real_repository(real_repo: Path) -> None:
    git(real_repo, "checkout", "-q", "main")
    out = json.loads(run_hook(bash("git push", real_repo)))["hookSpecificOutput"]
    assert "pushes to main" in out["permissionDecisionReason"]
    git(real_repo, "checkout", "-q", "--detach")
    out = json.loads(run_hook(bash("git push", real_repo)))["hookSpecificOutput"]
    assert "detached" in out["permissionDecisionReason"]


def test_branch_and_tag_with_one_name_on_a_real_repository(real_repo: Path) -> None:
    git(real_repo, "checkout", "-q", "main")
    git(real_repo, "tag", "main")
    git(real_repo, "config", "push.default", "current")
    out = json.loads(run_hook(bash("git push", real_repo)))["hookSpecificOutput"]
    assert "pushes to main" in out["permissionDecisionReason"]


def test_settings_and_default_branch_on_a_real_repository(real_repo: Path) -> None:
    git(real_repo, "config", "push.followTags", "true")
    out = json.loads(run_hook(bash("git push origin feature", real_repo)))["hookSpecificOutput"]
    assert "followTags" in out["permissionDecisionReason"]
    git(real_repo, "config", "--unset", "push.followTags")
    git(real_repo, "config", "remote.origin.mirror", "true")
    out = json.loads(run_hook(bash("git push origin feature", real_repo)))["hookSpecificOutput"]
    assert "remote.origin.mirror" in out["permissionDecisionReason"]
    git(real_repo, "config", "--unset", "remote.origin.mirror")
    assert run_hook(bash("git push origin feature", real_repo)) == ""
    git(real_repo, "config", "--add", "remote.origin.push", "refs/heads/a:refs/heads/a")
    git(real_repo, "config", "--add", "remote.origin.push", "refs/heads/b:refs/heads/b")
    out = json.loads(run_hook(bash("git push origin feature", real_repo)))["hookSpecificOutput"]
    assert "remote.origin.push" in out["permissionDecisionReason"]
    git(real_repo, "config", "--unset-all", "remote.origin.push")
    git(real_repo, "remote", "set-head", "origin", "--delete")
    out = json.loads(run_hook(bash("git push origin feature", real_repo)))["hookSpecificOutput"]
    assert "default branch of origin" in out["permissionDecisionReason"]


def test_abbreviated_destination_on_a_real_repository(real_repo: Path) -> None:
    out = json.loads(run_hook(bash("git push origin feature:heads/main", real_repo)))["hookSpecificOutput"]
    assert "not a plain branch name" in out["permissionDecisionReason"]


def test_hook_ignores_other_tools_and_other_commands(real_repo: Path) -> None:
    assert run_hook({"tool_name": "Edit", "tool_input": {"file_path": "x"}}) == ""
    assert run_hook(bash("git status", real_repo)) == ""
    assert run_hook(bash("ls -la", real_repo)) == ""


def test_hook_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "could not read" in run_hook("not json: git push")
    assert run_hook("not json at all") == ""

    def boom(*_: object) -> None:
        raise RuntimeError("bug")

    monkeypatch.setattr(gate, "decide", boom)
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(json.dumps(bash("git push", Path("/")))))
    printed: list[str] = []
    monkeypatch.setattr("builtins.print", lambda text: printed.append(text))
    assert gate.main() == 0
    assert "the gate failed" in printed[0]


def test_unreadable_repository_fails_closed() -> None:
    class Broken(FakeRepo):
        def remotes(self) -> list[str]:
            raise gate.GateError("git remote failed")

    with pytest.raises(gate.GateError):
        decide("git push origin feature", Broken)
