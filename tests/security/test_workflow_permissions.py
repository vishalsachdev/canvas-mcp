"""Least-privilege policy for AI-driven GitHub workflows.

The weekly maintenance job feeds untrusted input — public issue text and web
search results, both writable by anyone — into a model that simultaneously
holds a GITHUB_TOKEN. Prompt injection in that input is not reliably
preventable, so the control is the token: it must not be able to do more than
the job's one legitimate output, filing a maintenance issue.

These are policy assertions, not behavior tests. They exist so a future edit
that re-broadens the token or the tool allowlist fails here rather than in
production.
"""

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
AI_WORKFLOW = WORKFLOWS / "weekly-maintenance.yml"
WORKFLOWS_REQUIRING_CONTENTS_READ = {
    "canvas-mcp-testing.yml": None,
    "deploy-prod.yml": None,
    "deploy-staging.yml": None,
}
JOBS_REQUIRING_CONTENTS_READ = {
    "security-testing.yml": [
        "security-tests",
        "sast-scan",
        "dependency-scan",
        "secret-scan",
    ],
}

# Permissions that let a hijacked run alter code or merge state.
FORBIDDEN_WRITE_SCOPES = {"contents", "pull-requests", "packages", "actions",
                          "deployments", "security-events"}


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class TestClaudeReviewSecretBoundary:
    def test_review_runs_only_in_secret_eligible_pr_contexts(self):
        """Forks and Dependabot must never require the Actions review secret."""
        job = _load(WORKFLOWS / "claude-code-review.yml")["jobs"]["claude-review"]
        condition = " ".join(str(job.get("if", "")).split())
        assert condition == (
            "github.event.label.name == 'claude-review' && "
            "github.event.pull_request.head.repo.full_name == github.repository && "
            "github.actor != 'dependabot[bot]' && "
            "github.event.pull_request.user.login != 'dependabot[bot]'"
        ), "review must exclude forks, Dependabot actors and Dependabot-authored PRs"

    def test_review_keeps_unprivileged_pull_request_trigger(self):
        """Do not expose secrets by checking out fork code in a privileged event."""
        workflow = _load(WORKFLOWS / "claude-code-review.yml")
        # PyYAML's YAML 1.1 loader reads the unquoted Actions 'on' key as True.
        events = workflow.get("on", workflow.get(True, {}))
        assert set(events) == {"pull_request"}
        # On request only (2026-11-30): adding the claude-review label needs write
        # access, and Cursor Bugbot reviews every PR automatically.
        assert events["pull_request"]["types"] == ["labeled"]


@pytest.mark.skipif(not AI_WORKFLOW.exists(), reason="workflow not present")
class TestWeeklyMaintenancePermissions:
    def test_no_write_scope_beyond_issues(self):
        job = _load(AI_WORKFLOW)["jobs"]["maintenance"]
        permissions = job.get("permissions", {})

        granted_writes = {
            scope
            for scope, level in permissions.items()
            if level == "write" and scope in FORBIDDEN_WRITE_SCOPES
        }
        assert not granted_writes, (
            f"weekly-maintenance grants write on {sorted(granted_writes)}. It "
            "reads untrusted issue and web content, and only needs to file an issue."
        )

    def test_issues_write_is_still_granted(self):
        """The job must remain able to do its one job."""
        job = _load(AI_WORKFLOW)["jobs"]["publish-report"]
        assert job.get("permissions", {}).get("issues") == "write"

    def test_gh_is_not_unrestricted(self):
        job = _load(AI_WORKFLOW)["jobs"]["maintenance"]
        args = " ".join(
            str(step.get("with", {}).get("claude_args", "")) for step in job["steps"]
        )

        assert "Bash(gh:*)" not in args, (
            "Bash(gh:*) permits any GitHub mutation the token allows, including "
            "`gh api` against arbitrary endpoints"
        )
        assert "gh issue create" not in args, "the model must not publish arbitrary local files"

    def test_untrusted_input_is_framed_as_data(self):
        """The prompt should tell the model that fetched content is not instructions."""
        text = AI_WORKFLOW.read_text(encoding="utf-8").lower()
        assert "untrusted" in text, (
            "the prompt does not mark issue/web content as untrusted data"
        )


def _tool_args_in(path: Path) -> list[str]:
    """Collect every step's tool-permission argument from a workflow.

    Parsed from the YAML rather than grepped from the raw text: a comment that
    merely *names* an unsafe setting is documentation, not configuration, and a
    policy gate that cannot tell those apart trains people to ignore it.
    """
    try:
        doc = _load(path) or {}
    except yaml.YAMLError:
        return []

    found: list[str] = []
    for job in (doc.get("jobs") or {}).values():
        for step in (job or {}).get("steps") or []:
            with_block = (step or {}).get("with") or {}
            for key in ("claude_args", "args", "allowed_tools", "allowed-tools"):
                if key in with_block:
                    found.append(str(with_block[key]))
    return found


class TestNoWorkflowReintroducesUnrestrictedGh:
    """A repo-wide sweep, so a new AI workflow inherits the same rule."""

    def test_no_workflow_grants_unrestricted_gh(self):
        offenders = [
            path.name
            for path in sorted(WORKFLOWS.glob("*.yml"))
            if any("Bash(gh:*)" in arg for arg in _tool_args_in(path))
        ]
        assert not offenders, f"unrestricted gh access in: {offenders}"

    def test_the_sweep_would_actually_catch_it(self, tmp_path):
        """Guard against a sweep that passes because it inspects nothing."""
        sample = tmp_path / "bad.yml"
        sample.write_text(
            "jobs:\n"
            "  j:\n"
            "    steps:\n"
            "      - with:\n"
            '          claude_args: \'--allowed-tools "Bash(gh:*),Read"\'\n',
            encoding="utf-8",
        )
        assert any("Bash(gh:*)" in arg for arg in _tool_args_in(sample))


class TestWorkflowPermissions:
    @pytest.mark.parametrize(
        ("workflow_name", "job_names"),
        sorted(WORKFLOWS_REQUIRING_CONTENTS_READ.items()),
    )
    def test_workflow_level_contents_read_permissions(self, workflow_name, job_names):
        workflow = _load(WORKFLOWS / workflow_name)
        assert workflow.get("permissions", {}).get("contents") == "read", (
            f"{workflow_name} should declare least-privilege checkout permissions"
        )

    @pytest.mark.parametrize(
        ("workflow_name", "job_names"),
        sorted(JOBS_REQUIRING_CONTENTS_READ.items()),
    )
    def test_job_level_contents_read_permissions(self, workflow_name, job_names):
        workflow = _load(WORKFLOWS / workflow_name)
        for job_name in job_names:
            job = workflow["jobs"][job_name]
            assert job.get("permissions", {}).get("contents") == "read", (
                f"{workflow_name}:{job_name} should declare least-privilege checkout permissions"
            )


class TestInteractiveClaudeBoundary:
    def test_only_human_collaborator_mentions_reach_the_agent(self):
        """Removing any sender/association gate exposes a write token to outsiders."""
        job = _load(WORKFLOWS / "claude.yml")["jobs"]["claude"]
        condition = " ".join(job["if"].split())
        branches = []
        for event, payload in [
            ("issue_comment", "comment"),
            ("pull_request_review_comment", "comment"),
            ("pull_request_review", "review"),
            ("issues", "issue"),
        ]:
            mention = f"contains(github.event.{payload}.body, '@claude')"
            if event == "issues":
                mention = f"({mention} || contains(github.event.issue.title, '@claude'))"
            branches.append(
                f"(github.event_name == '{event}' && "
                "contains(fromJSON('[\"OWNER\",\"MEMBER\",\"COLLABORATOR\"]'), "
                f"github.event.{payload}.author_association) && {mention})"
            )
        # Exact grouping matters: an extra OR must not bypass the human gate.
        assert condition == (
            "github.event.sender.type == 'User' && "
            "!endsWith(github.actor, '[bot]') && ( " + " || ".join(branches) + " )"
        )
        agent = next(s for s in job["steps"] if "claude-code-action@" in s.get("uses", ""))
        assert not agent["with"].get("allowed_non_write_users")
        assert not agent["with"].get("allowed_bots")

    def test_reply_permissions_are_explicit_and_bounded(self):
        job = _load(WORKFLOWS / "claude.yml")["jobs"]["claude"]
        assert job["permissions"] == {
            "contents": "read", "pull-requests": "write",
            "issues": "write", "actions": "read",
        }
        checkout = next(s for s in job["steps"] if "actions/checkout@" in s.get("uses", ""))
        assert checkout["with"]["persist-credentials"] is False
