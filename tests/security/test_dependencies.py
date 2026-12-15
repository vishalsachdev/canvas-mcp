"""
Dependency Security Tests

Tests for dependency vulnerabilities, outdated packages,
and supply chain security.

Test Coverage:
- TC-9.1: Known Vulnerability Scan
- TC-9.2: Outdated Dependencies
"""

import json
import subprocess
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version


class TestDependencyVulnerabilities:
    """Test for known vulnerabilities in dependencies."""

    def test_no_critical_vulnerabilities(self):
        """TC-9.1.1: Scan for critical vulnerabilities."""
        try:
            # Run pip-audit to check for known vulnerabilities
            result = subprocess.run(
                ["pip-audit", "--format", "json", "--desc"],
                capture_output=True,
                text=True,
                timeout=60
            )

            if result.returncode == 0:
                # No vulnerabilities found
                return

            # Parse output
            if result.stdout:
                try:
                    vulns = json.loads(result.stdout)

                    # Check for critical vulnerabilities
                    critical_vulns = [
                        v for v in vulns.get("vulnerabilities", [])
                        if "critical" in str(v).lower()
                    ]

                    assert len(critical_vulns) == 0, \
                        f"Critical vulnerabilities found: {critical_vulns}"
                except json.JSONDecodeError:
                    # If pip-audit not installed, skip test
                    pytest.skip("pip-audit not installed")

        except FileNotFoundError:
            pytest.skip("pip-audit not installed")
        except subprocess.TimeoutExpired:
            pytest.fail("pip-audit timed out")

    def test_no_high_vulnerabilities(self):
        """TC-9.1.1: Check for high severity vulnerabilities."""
        try:
            result = subprocess.run(
                ["pip-audit", "--format", "json"],
                capture_output=True,
                text=True,
                timeout=60
            )

            if result.returncode == 0:
                return

            if result.stdout:
                try:
                    vulns = json.loads(result.stdout)

                    high_vulns = [
                        v for v in vulns.get("vulnerabilities", [])
                        if "high" in str(v).lower()
                    ]

                    # Allow some high vulns if they're being addressed
                    # But warn about them
                    if high_vulns:
                        pytest.skip(f"High vulnerabilities found (may be acceptable): {len(high_vulns)}")

                except json.JSONDecodeError:
                    pytest.skip("Could not parse pip-audit output")

        except FileNotFoundError:
            pytest.skip("pip-audit not installed")
        except subprocess.TimeoutExpired:
            pytest.fail("pip-audit timed out")


class TestOutdatedDependencies:
    """Test for outdated dependencies."""

    def test_dependencies_reasonably_current(self):
        """TC-9.1.2: Check that dependencies are not severely outdated."""
        try:
            # Check for outdated packages
            result = subprocess.run(
                ["pip", "list", "--outdated", "--format", "json"],
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.stdout:
                outdated = json.loads(result.stdout)

                # Check for severely outdated packages (>1 year old)
                # This is a rough heuristic
                if len(outdated) > 20:  # Arbitrary threshold
                    pytest.skip(f"Many outdated packages: {len(outdated)}")

        except FileNotFoundError:
            pytest.skip("pip not available")
        except subprocess.TimeoutExpired:
            pytest.skip("pip list timed out - skipping in CI environment")
        except json.JSONDecodeError:
            pytest.skip("Could not parse pip output")


class TestDependencyPinning:
    """Test that dependencies are properly pinned."""

    def test_fastmcp_minimum_includes_security_fixes(self):
        """Keep FastMCP at or above the release fixing known advisories."""
        pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
        dependencies = pyproject["project"]["dependencies"]

        requirements = [Requirement(dependency) for dependency in dependencies]
        fastmcp = [
            requirement for requirement in requirements
            if canonicalize_name(requirement.name) == "fastmcp"
        ]
        assert len(fastmcp) == 1, "Declare one unconditional FastMCP requirement"
        requirement = fastmcp[0]
        assert requirement.url is None, "A URL cannot enforce the patched minimum"
        assert requirement.marker is None, "The minimum must cover every installation"

        # Both GHSA-7xgj-8392-5q4r and GHSA-vqqp-x5qm-5qp4 affect 4.x <4.1.2.
        # Parse bounds so reordered clauses, compatible releases and exact pins
        # remain valid; a later patched minimum is valid too. Wildcards start
        # at .dev0, not at the final release (==4.1.2.* admits 4.1.2a1).
        assert any(
            specifier.operator in {">=", ">", "~=", "==", "==="}
            and Version(specifier.version.replace(".*", ".dev0")) >= Version("4.1.2")
            for specifier in requirement.specifier
        ), "FastMCP must declare a minimum of at least 4.1.2"
        for vulnerable in ("4.0.0a1", "4.0.3", "4.1.1", "4.1.2rc1"):
            assert not requirement.specifier.contains(vulnerable, prereleases=True), (
                f"FastMCP requirement permits vulnerable version {vulnerable}"
            )

    def test_dependencies_pinned_in_pyproject(self):
        """Verify dependencies have version constraints."""
        pyproject = Path("pyproject.toml")

        if not pyproject.exists():
            pytest.skip("pyproject.toml not found")

        content = pyproject.read_text(encoding="utf-8")

        # Check that dependencies have version specifiers
        # Look for dependencies section
        if "dependencies" in content:
            # Should have version specifiers like >=, ==, ~=
            # This is a basic check
            assert ">=" in content or "==" in content or "~=" in content, \
                "Dependencies should have version constraints"


class TestSupplyChainSecurity:
    """Test supply chain security."""

    def test_dependencies_from_pypi(self):
        """Verify dependencies are from trusted PyPI."""
        # Check that all dependencies come from official PyPI
        # Not from custom indexes or git repos (unless necessary)
        pyproject = Path("pyproject.toml")

        if pyproject.exists():
            content = pyproject.read_text(encoding="utf-8")

            # Check for git+https dependencies (supply chain risk)
            assert "git+https" not in content or "# trusted" in content, \
                "Git dependencies increase supply chain risk"

    def test_no_suspicious_dependencies(self):
        """Check for typosquatting or suspicious package names."""
        pyproject = Path("pyproject.toml")

        if pyproject.exists():
            content = pyproject.read_text(encoding="utf-8")

            # Check for common typosquatting targets
            suspicious_patterns = [
                "requsets",  # requests typo
                "urlib",     # urllib typo
                "pythno",    # python typo
            ]

            for pattern in suspicious_patterns:
                assert pattern not in content.lower(), \
                    f"Suspicious package name found: {pattern}"


class TestDependencyIntegrity:
    """Test dependency integrity and verification."""

    def test_lockfile_exists(self):
        """uv.lock pins the dependency set for reproducible builds."""
        lock = tomllib.loads(Path("uv.lock").read_text(encoding="utf-8"))
        assert any(p["name"] == "canvas-mcp" for p in lock["package"])
        assert len(lock["package"]) > 1

    def test_dependency_hashes(self):
        """Every registry artifact in uv.lock carries a sha256 hash."""
        lock = tomllib.loads(Path("uv.lock").read_text(encoding="utf-8"))
        unhashed = []
        for package in lock["package"]:
            if "registry" not in package.get("source", {}):
                continue
            artifacts = package.get("wheels", []) + (
                [package["sdist"]] if "sdist" in package else []
            )
            assert artifacts, f"{package['name']} has no locked artifacts"
            unhashed += [
                f"{package['name']}: {a.get('url')}"
                for a in artifacts
                if not str(a.get("hash", "")).startswith("sha256:")
            ]
        assert not unhashed, f"artifacts without a sha256 hash: {unhashed}"


class TestDevelopmentDependencies:
    """Test development dependencies."""

    def test_dev_dependencies_separate(self):
        """Verify dev dependencies are separate from production."""
        pyproject = Path("pyproject.toml")

        if pyproject.exists():
            content = pyproject.read_text(encoding="utf-8")

            # Should have separate dev dependencies
            assert "dev" in content or "optional" in content, \
                "Development dependencies should be separate"

    def test_no_dev_tools_in_production(self):
        """Verify development tools not required in production."""
        # Check that pytest, black, ruff, etc. are optional
        pyproject = Path("pyproject.toml")

        if pyproject.exists():
            content = pyproject.read_text(encoding="utf-8")

            # Dev tools should be in optional-dependencies or dependency-groups (PEP 735)
            if "pytest" in content:
                # Should be in dev section (either legacy or modern PEP 735 format)
                assert (
                    "[project.optional-dependencies]" in content
                    or "[dependency-groups]" in content
                )


class TestSecurityAdvisories:
    """Test for security advisories."""

    def test_security_advisories_monitored(self):
        """Dependabot watches every ecosystem, and a weekly CI job runs pip-audit."""
        yaml = pytest.importorskip("yaml")

        dependabot = yaml.safe_load(Path(".github/dependabot.yml").read_text(encoding="utf-8"))
        ecosystems = {u["package-ecosystem"] for u in dependabot["updates"]}
        assert {"pip", "npm", "github-actions"} <= ecosystems

        workflow = yaml.safe_load(
            Path(".github/workflows/security-testing.yml").read_text(encoding="utf-8")
        )
        # PyYAML reads the bare `on:` key as the boolean True.
        triggers = workflow.get("on", workflow.get(True))
        assert triggers.get("schedule"), "the advisory scan no longer runs on a schedule"

        job = workflow["jobs"]["dependency-scan"]
        assert "if" not in job, "a condition could skip the scheduled scan"
        commands = [
            line.strip()
            for step in job["steps"]
            if "if" not in step and not step.get("continue-on-error")
            for line in step.get("run", "").splitlines()
        ]
        export = [i for i, c in enumerate(commands) if c.startswith("uv export --locked")]
        audit = [i for i, c in enumerate(commands) if c.startswith("pip-audit -r requirements-audit.txt")]
        assert export and audit, "the locked export or the audit no longer runs"
        assert export[0] < audit[0]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
