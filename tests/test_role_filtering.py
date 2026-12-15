"""Tests for role-based tool filtering."""

import pytest
from fastmcp import FastMCP

from canvas_mcp.server import register_all_tools


async def _get_tool_names(mcp: FastMCP) -> set[str]:
    """Extract registered tool names from a FastMCP instance."""
    return {tool.name for tool in await mcp.list_tools()}


def _pin_default_profile(monkeypatch) -> None:
    """Clear the opt-in gates so a developer's environment cannot change the counts.

    conftest.py already pins ACCESSIBILITY_CHECKERS and KALTURA_ENABLED.
    """
    from canvas_mcp.core.config import reset_config

    monkeypatch.delenv("EXECUTE_TYPESCRIPT_ENABLED", raising=False)
    monkeypatch.delenv("STUDENT_WRITE_TOOLS", raising=False)
    reset_config()


STUDENT_ONLY_TOOLS = {
    # Inbox recipient lookup is read-only and always on; its send/reply
    # siblings are STUDENT_WRITE_TOOLS-gated (see test below).
    "find_message_recipients",
    # student grade insight (read-only, caller-scoped)
    "get_my_assignment_scores",
    "calculate_grade_scenarios",
    # calendar and planner reads (tools/student_calendar.py)
    "list_calendar_events",
    "get_calendar_event",
    "list_planner_notes",
    "list_planner_items",
    # Read-only quiz awareness; registered only for the student profile.
    "list_quizzes",
    "get_quiz_details",
    "get_my_upcoming_assignments",
    "get_my_submission_status",
    "get_my_course_grades",
    "get_my_todo_items",
    "get_my_peer_reviews_todo",
    # cross-course "what's new" feed (tools/student_feed.py)
    "list_my_announcements",
    "get_my_activity_stream",
}

# Read-only tools scoped to the caller's own groups (tools/student_groups.py).
# Student profile only: educators already have the course-wide list_groups.
STUDENT_GROUP_TOOLS = {
    "list_my_groups",
    "get_group_members",
    "list_group_files",
}

# Calendar/planner writes: student profile only, and only when the operator
# names them in STUDENT_WRITE_TOOLS.
STUDENT_CALENDAR_WRITE_TOOLS = {
    "create_planner_note",
    "update_planner_note",
    "delete_planner_note",
    "mark_planner_item_complete",
    "create_personal_calendar_event",
    "delete_personal_calendar_event",
}

# Student write tools stay out of every default registry.
STUDENT_MESSAGING_WRITE_TOOLS = {"send_message", "reply_to_conversation"}

SHARED_TOOLS = {
    # courses
    "list_courses",
    "get_course_details",
    "get_course_content_overview",
    # shared content (pages + module items)
    "list_pages",
    "get_page_content",
    "get_page_details",
    "get_front_page",
    "list_module_items",
    # shared assignments
    "list_assignments",
    "get_assignment_details",
    # shared discussions
    "list_discussion_topics",
    "list_group_discussion_topics",
    # Announcements are student-visible course content and this tool is
    # read-only, so every role gets an announcements-only listing (issue #238).
    "list_announcements",
    "get_discussion_topic_details",
    "list_discussion_entries",
    "get_discussion_entry_details",
    "get_discussion_with_replies",
    "post_discussion_entry",
    "reply_to_discussion_entry",
    # shared modules
    "list_modules",
    "get_course_structure",
    # shared files
    "list_course_files",
    "download_course_file",
    # shared messaging
    "list_conversations",
    "get_conversation_details",
    "get_unread_count",
    "mark_conversations_read",
    # discovery
    "search_canvas_tools",
    # self-identity (issue #171) — caller-scoped, no roster permission needed
    "get_my_enrollments",
    "get_my_profile",
}

# These two answer only about the authenticated caller, so unlike
# check_enrollment they must be available under EVERY profile.
SELF_IDENTITY_TOOLS = {"get_my_enrollments", "get_my_profile"}

# A sample of educator-only tools to check (not exhaustive, just representative)
EDUCATOR_ONLY_SAMPLE = {
    "create_assignment",
    "update_assignment",
    "bulk_grade_submissions",
    "create_content_migration",
    "get_content_migration_status",
    "create_announcement",
    "create_module",
    "upload_course_file",
    "create_page",
    # Writing a syllabus needs an instructor-scoped token, so it must not leak
    # into the student profile even though its read twin get_syllabus is shared.
    "update_syllabus",
    "list_users",
    "get_student_analytics",
}


class TestRoleFiltering:
    """Test that role-based filtering registers the correct tools."""

    @pytest.mark.asyncio
    async def test_student_role_includes_student_tools(self):
        mcp = FastMCP(name="test-student")
        register_all_tools(mcp, role="student")
        tools = await _get_tool_names(mcp)
        for tool in STUDENT_ONLY_TOOLS:
            assert tool in tools, f"Student role should include {tool}"

    @pytest.mark.asyncio
    async def test_student_role_includes_group_tools(self):
        mcp = FastMCP(name="test-student")
        register_all_tools(mcp, role="student")
        tools = await _get_tool_names(mcp)
        missing = STUDENT_GROUP_TOOLS - tools
        assert not missing, f"Student role should include group tools {sorted(missing)}"

    @pytest.mark.asyncio
    async def test_educator_role_excludes_student_group_tools(self):
        mcp = FastMCP(name="test-educator")
        register_all_tools(mcp, role="educator")
        tools = await _get_tool_names(mcp)
        leaked = STUDENT_GROUP_TOOLS & tools
        assert not leaked, f"Educator role should NOT include {sorted(leaked)}"

    @pytest.mark.asyncio
    async def test_student_role_includes_shared_tools(self):
        mcp = FastMCP(name="test-student")
        register_all_tools(mcp, role="student")
        tools = await _get_tool_names(mcp)
        for tool in SHARED_TOOLS:
            assert tool in tools, f"Student role should include shared tool {tool}"

    @pytest.mark.asyncio
    async def test_student_role_excludes_educator_tools(self):
        mcp = FastMCP(name="test-student")
        register_all_tools(mcp, role="student")
        tools = await _get_tool_names(mcp)
        for tool in EDUCATOR_ONLY_SAMPLE:
            assert tool not in tools, f"Student role should NOT include {tool}"

    @pytest.mark.asyncio
    async def test_educator_role_includes_shared_tools(self):
        mcp = FastMCP(name="test-educator")
        register_all_tools(mcp, role="educator")
        tools = await _get_tool_names(mcp)
        for tool in SHARED_TOOLS:
            assert tool in tools, f"Educator role should include shared tool {tool}"

    @pytest.mark.asyncio
    async def test_educator_role_includes_educator_tools(self):
        mcp = FastMCP(name="test-educator")
        register_all_tools(mcp, role="educator")
        tools = await _get_tool_names(mcp)
        for tool in EDUCATOR_ONLY_SAMPLE:
            assert tool in tools, f"Educator role should include {tool}"

    @pytest.mark.asyncio
    async def test_educator_role_excludes_student_tools(self):
        mcp = FastMCP(name="test-educator")
        register_all_tools(mcp, role="educator")
        tools = await _get_tool_names(mcp)
        for tool in STUDENT_ONLY_TOOLS:
            assert tool not in tools, f"Educator role should NOT include {tool}"

    @pytest.mark.asyncio
    async def test_all_role_includes_everything(self):
        mcp = FastMCP(name="test-all")
        register_all_tools(mcp, role="all")
        tools = await _get_tool_names(mcp)
        all_expected = (
            STUDENT_ONLY_TOOLS | STUDENT_GROUP_TOOLS | SHARED_TOOLS | EDUCATOR_ONLY_SAMPLE
        )
        for tool in all_expected:
            assert tool in tools, f"'all' role should include {tool}"

    @pytest.mark.asyncio
    async def test_all_role_is_default(self):
        mcp_default = FastMCP(name="test-default")
        register_all_tools(mcp_default)
        default_tools = await _get_tool_names(mcp_default)

        mcp_all = FastMCP(name="test-all")
        register_all_tools(mcp_all, role="all")
        all_tools = await _get_tool_names(mcp_all)

        assert default_tools == all_tools, "Default should match 'all' role"

    @pytest.mark.asyncio
    async def test_no_tools_lost_across_roles(self):
        """Every tool in 'all' must appear in either student or educator (or both)."""
        mcp_all = FastMCP(name="test-all")
        register_all_tools(mcp_all, role="all")
        all_tools = await _get_tool_names(mcp_all)

        mcp_student = FastMCP(name="test-student")
        register_all_tools(mcp_student, role="student")
        student_tools = await _get_tool_names(mcp_student)

        mcp_educator = FastMCP(name="test-educator")
        register_all_tools(mcp_educator, role="educator")
        educator_tools = await _get_tool_names(mcp_educator)

        combined = student_tools | educator_tools
        missing = all_tools - combined
        assert not missing, f"Tools in 'all' but missing from student+educator: {missing}"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("role", ["student", "educator", "all"])
    async def test_self_identity_tools_registered_for_every_role(self, role):
        """They need no roster permission, so no profile may omit them (#171)."""
        mcp = FastMCP(name=f"test-{role}")
        register_all_tools(mcp, role=role)
        tools = await _get_tool_names(mcp)
        for tool in SELF_IDENTITY_TOOLS:
            assert tool in tools, f"Role '{role}' should include {tool}"

    @pytest.mark.asyncio
    async def test_check_enrollment_stays_educator_only(self):
        """Contrast: the roster-reading tool is NOT a self-identity tool."""
        mcp = FastMCP(name="test-student")
        register_all_tools(mcp, role="student")
        assert "check_enrollment" not in await _get_tool_names(mcp)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("role", ["student", "educator", "all"])
    async def test_student_messaging_writes_absent_by_default(self, role, monkeypatch):
        monkeypatch.delenv("STUDENT_WRITE_TOOLS", raising=False)
        mcp = FastMCP(name=f"test-{role}")
        register_all_tools(mcp, role=role)
        tools = await _get_tool_names(mcp)
        assert not STUDENT_MESSAGING_WRITE_TOOLS & tools

    @pytest.mark.asyncio
    async def test_student_messaging_writes_follow_student_write_tools(self, monkeypatch):
        """Opt-in registers them for students only, never via the educator profile."""
        from canvas_mcp.core.config import reset_config

        monkeypatch.setenv("STUDENT_WRITE_TOOLS", "send_message,reply_to_conversation")
        reset_config()
        student = FastMCP(name="test-student")
        register_all_tools(student, role="student")
        assert STUDENT_MESSAGING_WRITE_TOOLS <= await _get_tool_names(student)

        educator = FastMCP(name="test-educator")
        register_all_tools(educator, role="educator")
        assert not STUDENT_MESSAGING_WRITE_TOOLS & await _get_tool_names(educator)

    @pytest.mark.asyncio
    async def test_student_tool_count(self, monkeypatch):
        """Student role registers 52 tools with no opt-in gates set.

        This counts tools registered before the write policy is applied; the
        policy can remove some of them before a client sees the list.
        """
        _pin_default_profile(monkeypatch)
        mcp = FastMCP(name="test-student")
        register_all_tools(mcp, role="student")
        tools = await _get_tool_names(mcp)
        assert len(tools) == 52, f"Expected 52 registered student tools, got {len(tools)}: {sorted(tools)}"

    @pytest.mark.asyncio
    async def test_educator_tool_count(self, monkeypatch):
        """Educator role registers 96 tools with no opt-in gates set.

        This counts tools registered before the write policy is applied; the
        policy can remove some of them before a client sees the list.
        """
        _pin_default_profile(monkeypatch)
        mcp = FastMCP(name="test-educator")
        register_all_tools(mcp, role="educator")
        tools = await _get_tool_names(mcp)
        assert len(tools) == 96, f"Expected 96 registered educator tools, got {len(tools)}: {sorted(tools)}"
