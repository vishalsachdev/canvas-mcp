"""
FERPA-Related Privacy Control Tests

Tests for privacy controls relevant to Family Educational Rights and Privacy
Act workflows, focusing on student data protection and PII handling. Passing
these tests does not establish institutional compliance.

Test Coverage:
- TC-1.1: PII Anonymization
- TC-1.2: Audit Logging
- TC-1.3: Data Retention
"""

import json
import os
from unittest.mock import patch

import pytest

from canvas_mcp.core.anonymization import anonymize_response_data
from canvas_mcp.core.config import Config


class TestPIIAnonymization:
    """Test student PII anonymization functionality."""

    def test_student_name_anonymization(self):
        """TC-1.1.1: Verify student names are anonymized when enabled."""
        # Setup
        sample_data = {
            "user": {
                "name": "John Doe",
                "id": 12345,
                "email": "john.doe@example.com"
            }
        }

        # Test with anonymization enabled
        with patch.dict(os.environ, {"ENABLE_DATA_ANONYMIZATION": "true"}):
            result = anonymize_response_data(sample_data, "test_endpoint")

            # Verify name is anonymized
            assert result["user"]["name"] != "John Doe"
            assert result["user"]["name"].startswith("Student_")
            # Verify ID preserved for functionality
            assert result["user"]["id"] == 12345

    def test_student_email_anonymization(self):
        """TC-1.1.2: Verify student emails are anonymized."""
        sample_data = {
            "user": {
                "name": "Jane Smith",
                "id": 54321,  # ID is required for anonymization
                "email": "jane.smith@university.edu"
            }
        }

        with patch.dict(os.environ, {"ENABLE_DATA_ANONYMIZATION": "true"}):
            result = anonymize_response_data(sample_data, "test_endpoint")

            # Verify email is anonymized (format: student_xxxx@example.edu)
            assert result["user"]["email"] != "jane.smith@university.edu"
            assert "@example.edu" in result["user"]["email"]

    def test_anonymization_consistency(self):
        """TC-1.1.1: Verify same student gets same anonymous ID across calls."""
        sample_data = {
            "user": {"name": "Test Student", "id": 99999}
        }

        with patch.dict(os.environ, {"ENABLE_DATA_ANONYMIZATION": "true"}):
            result1 = anonymize_response_data(sample_data.copy(), "test_endpoint")
            result2 = anonymize_response_data(sample_data.copy(), "test_endpoint")

            # Same student should get same anonymous name
            assert result1["user"]["name"] == result2["user"]["name"]

    @pytest.mark.asyncio
    async def test_error_body_kept_out_of_client_logs_and_formatter(self, monkeypatch):
        """TC-1.1.3: make_canvas_request's error logging and format_canvas_error omit the body.

        Covers only those two functions: the client's error and audit log calls
        record no text from a Canvas error body, and format_canvas_error renders
        the status code alone.
        """
        from types import SimpleNamespace

        import httpx

        from canvas_mcp.core import audit
        from canvas_mcp.core import client as cm
        from canvas_mcp.core.untrusted_content import format_canvas_error

        email = "pat.example@school.example"
        for name in ("http_client", "_http_client_loop_ref",
                     "_request_semaphore", "_semaphore_loop_ref"):
            monkeypatch.setattr(cm, name, None)
        config = SimpleNamespace(
            canvas_api_url="https://canvas.example/api/v1", canvas_api_token="synthetic",
            max_concurrent_requests=2, api_timeout=1, log_api_requests=False,
            enable_data_anonymization=False, anonymization_debug=False,
        )
        monkeypatch.setattr("canvas_mcp.core.config.get_config", lambda: config)
        monkeypatch.setattr(cm, "get_request_credentials", lambda: None)
        monkeypatch.setattr(cm, "is_http_request_active", lambda: False)

        logged = []
        monkeypatch.setattr(cm, "log_error", lambda *a, **kw: logged.append((a, kw)))
        monkeypatch.setattr(audit, "log_data_access", lambda *a, **kw: logged.append((a, kw)))

        def transport(request):
            return httpx.Response(404, json={"errors": [{"message": f"no user {email}"}]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            with patch.object(cm, "_get_http_client", return_value=client):
                result = await cm.make_canvas_request("get", "/courses/101/users/202")

        assert "error" in result
        assert logged, "the error path logged nothing, so the check below is vacuous"
        assert email not in repr(logged)
        rendered = format_canvas_error(result["error"])
        assert rendered == "HTTP error: 404"
        assert email not in rendered

    def test_no_pii_in_logs(self):
        """TC-1.1.4: Verify PII is redacted in log context when redaction is enabled."""
        from canvas_mcp.core.logging import _sanitize_context

        context = {
            "user_id": 12345,
            "email": "student@university.edu",
            "name": "John Doe",
        }
        with patch.dict(os.environ, {"LOG_REDACT_PII": "true"}):
            result = _sanitize_context(context)

        assert result["user_id"] == "[REDACTED]"
        assert result["email"] == "[REDACTED]"
        assert result["name"] == "[REDACTED]"


class TestAuditLogging:
    """Test audit logging for PII access."""

    def test_pii_access_logged(self, capsys):
        """TC-1.2.1: Verify data access creates audit log entry when enabled."""
        import tempfile

        from canvas_mcp.core import config as cfg_mod
        from canvas_mcp.core.audit import (
            init_audit_logging,
            log_data_access,
            reset_audit_state,
        )

        reset_audit_state()
        with patch.dict(os.environ, {
            "LOG_ACCESS_EVENTS": "true",
            "LOG_EXECUTION_EVENTS": "false",
            "CANVAS_API_TOKEN": "test",
            "AUDIT_LOG_DIR": tempfile.mkdtemp(),
        }):
            old = cfg_mod._config
            cfg_mod._config = None
            try:
                init_audit_logging()
                with patch("canvas_mcp.core.audit.datetime") as audit_datetime:
                    audit_datetime.now.return_value.isoformat.return_value = (
                        "2026-09-08T04:38:06.123456+00:00"
                    )
                    log_data_access("GET", "/courses/123/users/456", "success")
                captured = capsys.readouterr()
                event = json.loads(captured.err)
                assert event["event_type"] == "data_access"
                assert event["endpoint"] == "/courses/***/users/***"
            finally:
                cfg_mod._config = old
                reset_audit_state()


class TestDataRetention:
    """Test data retention and cleanup."""

    @pytest.mark.asyncio
    async def test_temporary_files_cleanup(self, monkeypatch):
        """TC-1.3.1: execute_typescript deletes its temp script after the run.

        Bulk-grading scripts can carry student IDs or grades in literals.
        """
        from unittest.mock import AsyncMock, MagicMock

        from fastmcp import FastMCP

        from canvas_mcp.core.config import reset_config
        from canvas_mcp.tools.code_execution import (
            _SandboxNode,
            register_code_execution_tools,
        )

        monkeypatch.setenv("CANVAS_API_TOKEN", "test-token")
        monkeypatch.setenv("CANVAS_API_URL", "https://canvas.invalid/api/v1")
        monkeypatch.setenv("ENABLE_TS_SANDBOX", "true")
        monkeypatch.setenv("TS_SANDBOX_MODE", "local")
        reset_config()
        captured = {}
        mcp = FastMCP("cleanup-test")
        with patch.object(mcp, "tool", lambda *a, **kw: (lambda fn: captured.setdefault(fn.__name__, fn))):
            register_code_execution_tools(mcp)

        seen = {}

        async def communicate(input=None):
            script = next(a for a in spawn.call_args.args if str(a).endswith(".ts"))
            seen["script"] = script
            seen["existed_during_run"] = os.path.exists(script)
            return b"ok\n", b""

        process = MagicMock(communicate=communicate, returncode=0)
        try:
            with patch(
                "canvas_mcp.tools.code_execution._find_sandbox_node",
                return_value=(_SandboxNode("/usr/bin/node", False), None),
            ), patch(
                "canvas_mcp.tools.code_execution.asyncio.create_subprocess_exec",
                new_callable=AsyncMock, return_value=process,
            ) as spawn:
                await captured["execute_typescript"](code="console.log('Student 202: 87');")
        finally:
            reset_config()

        assert seen["existed_during_run"]
        assert not os.path.exists(seen["script"])


class TestComplianceFeatures:
    """Test FERPA-related privacy controls."""

    def test_anonymization_config_option(self):
        """ENABLE_DATA_ANONYMIZATION turns anonymization on (the default) or off."""
        with patch.dict(os.environ, {"ENABLE_DATA_ANONYMIZATION": "true"}):
            assert Config().enable_data_anonymization is True
        with patch.dict(os.environ, {"ENABLE_DATA_ANONYMIZATION": "false"}):
            assert Config().enable_data_anonymization is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
