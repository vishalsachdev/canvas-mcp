# GitHub Actions Workflows

This directory contains automated workflows for the Canvas MCP project.

## Release and Publishing Workflows

### create-release.yml
**Purpose**: Automatically creates GitHub releases and updates the README with release information.

**Triggers**:
- Tag push matching `v*` pattern (e.g., `v1.0.7`)
- Manual workflow dispatch (for testing)

**What it does**:
1. Extracts version information from the tag
2. Generates release notes from commit history since last tag
3. Creates a GitHub release with the generated notes
4. Updates the README.md "Latest Release" section with:
   - New version number
   - Release date
   - Link to full release notes
5. Commits and pushes the README changes to main branch
   - If main is protected, creates a PR instead

**Manual testing**:
```bash
# Option 1: Via GitHub UI
Go to Actions → "Create Release and Update README" → Run workflow
Enter tag name (e.g., v1.0.7-test)

# Option 2: Via gh CLI
gh workflow run create-release.yml -f tag_name=v1.0.7-test
```

### publish-mcp.yml
**Purpose**: Publishes the package to PyPI and MCP Registry.

**Triggers**:
- Tag push matching `v*` pattern (e.g., `v1.0.7`)

**What it does**:
1. Runs tests to ensure code quality
2. Builds the Python package
3. Publishes to PyPI using OIDC authentication
4. Publishes to MCP Registry

**Prerequisites**:
- PyPI trusted publisher configured
- Package version in `pyproject.toml` and `src/canvas_mcp/__init__.py` must match the pushed tag; while the workflow doesn't explicitly validate this, a mismatch will cause confusion as the published package version won't match the git tag

## Deployment Workflows

### deploy-prod.yml
**Purpose**: Builds the container image and deploys it to the hosted production slot.

**Triggers**:
- Tag push matching `v*`
- Manual workflow dispatch (to ship an unreleased `main`)

Merging to `main` does not deploy production.

### deploy-staging.yml
**Purpose**: Builds the container image and deploys it to the hosted staging slot.

**Triggers**:
- Push to the `staging` branch (changes only under `docs/`, `tools/` or in Markdown files are ignored)
- Manual workflow dispatch

## Code Quality Workflows

### claude-code-review.yml
**Purpose**: Automated code review using Claude.

**Triggers**:
- On request only: add the `claude-review` label to a PR (remove and re-add it to run again)
- Cursor Bugbot reviews every PR automatically; `@claude` mentions go to `claude.yml`

The review job runs only for same-repository PRs whose author and triggering
actor are not Dependabot. Fork and Dependabot runs do not receive the Actions
review secret, so this job is skipped for them. A skipped job means no Claude
review ran; obtain a separate maintainer review before merging. Application
tests and security scans continue to run for those PRs. Same-repository human
PRs still fail explicitly if the review secret is missing.

Keep the `pull_request` trigger. Do not switch to a privileged
`pull_request_target` workflow that checks out contributor code to obtain
secrets. See [GitHub's Dependabot Actions restrictions](https://docs.github.com/en/code-security/dependabot/troubleshooting-dependabot/troubleshooting-dependabot-on-github-actions).

### closing-keyword-guard.yml
**Purpose**: Catches a closing keyword (`fixes`, `closes`, `resolves #N`) that would close an issue by accident. On a pull request the check fails before the merge. On a push to `main` GitHub has already closed the issue, so the job only reports it; for direct pushes, the local commit hook is what prevents it.

**Triggers**:
- Pull requests (opened, edited, reopened, synchronize)
- Push to `main`

See the Git Workflow section of `CLAUDE.md` for the allowed forms.

## Testing Workflows

### canvas-mcp-testing.yml
**Purpose**: Runs the test suite.

**Triggers**:
- Pull requests to `main`
- Push to `main` and `development`

**What it does**:
- Runs Ruff and mypy (`lint`)
- Runs the full pytest suite on Ubuntu with Python 3.11, 3.12, 3.13 and 3.14 (`test`)
- Runs the full pytest suite on Windows with Python 3.14, with UTF-8 mode on (`test-windows`)
- Builds and tests the TypeScript code API, and checks the formal proofs
- `test-enhancements` is the required check: it passes only when all of the above test jobs pass

### security-testing.yml
**Purpose**: Security scanning and vulnerability detection.

**Triggers**:
- Pull requests
- Push to main branch
- Scheduled (weekly)

**What it does**:
- Runs Bandit for Python security issues
- Scans dependencies for known vulnerabilities
- Checks for secrets in code

## Maintenance Workflows

### weekly-maintenance.yml
**Purpose**: Automated weekly maintenance tasks.

**Triggers**:
- Scheduled (Sunday at midnight UTC)
- Manual workflow dispatch

**What it does**:
- Checks for outdated dependencies
- Reviews Canvas API compatibility
- Scans for code quality issues
- Creates maintenance report as GitHub issue

### auto-label-issues.yml
**Purpose**: Automatically labels issues based on content.

**Triggers**:
- New issues created

### impact-stats.yml
**Purpose**: Collects GitHub, PyPI and npm statistics, deploys the site to Cloudflare Pages, and commits the updated statistics to `main`.

**Triggers**:
- Scheduled (Mondays 15:00 UTC)
- Manual workflow dispatch

### scorecard.yml
**Purpose**: Runs OSSF Scorecard and publishes the result to the OpenSSF API.

**Triggers**:
- Push to `main`
- Branch protection rule changes
- Scheduled (weekly, Mondays)
- Manual workflow dispatch

## Interactive Workflows

### claude.yml
**Purpose**: Interactive Claude integration for pull requests.

**Triggers**:
- Comments mentioning `@claude` in pull requests

## Workflow Best Practices

1. **Testing workflows before merge**: Most workflows have `workflow_dispatch` triggers for manual testing
2. **Skipping CI**: Use `[skip ci]` in commit messages to prevent workflow loops
3. **Protected branches**: Workflows that commit changes (like `create-release.yml`) will create PRs if main is protected
4. **Secrets management**: All workflows use GitHub secrets for authentication, never hardcode credentials

## Release Process

To create a new release:

1. **Update version files**:
   ```bash
   # Edit pyproject.toml and src/canvas_mcp/__init__.py
   git commit -am "chore: bump version to X.Y.Z"
   git push
   ```

2. **Create and push tag**:
   ```bash
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

3. **Automated process**:
   - `publish-mcp.yml` publishes to PyPI and MCP Registry
   - `create-release.yml` creates GitHub release and updates README
   - README "Latest Release" section is automatically updated
   - GitHub repository right panel shows the new release

4. **Verify**:
   - Check GitHub releases page for new release
   - Verify README.md shows correct version
   - Confirm PyPI shows new version
   - Check MCP Registry listing

## Troubleshooting

### Release workflow fails to push README changes
- If main branch is protected, the workflow will create a PR instead
- Review and merge the PR to complete the release process

### Publish workflow fails
- Verify version numbers match in all files
- Check PyPI trusted publisher configuration
- Ensure all tests pass before tagging
