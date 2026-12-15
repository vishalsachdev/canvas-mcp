"""Local exports of student data are saved as new files with mode 0o600.

Covers the shared helper and the three tools that use it:
generate_peer_review_report, extract_peer_review_dataset and
create_student_anonymization_map. On macOS and Linux an existing export is
replaced, not rewritten, and a failed save leaves it untouched. On Windows the
helper writes in place with a plain open(path, "w"), so those checks are
POSIX-only there.
"""

import json
import os
import stat
import sys
import tempfile
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastmcp import FastMCP

from canvas_mcp.core.peer_reviews import PeerReviewAnalyzer
from canvas_mcp.core.private_files import open_private_text_file
from canvas_mcp.tools.admin_tools import register_admin_tools
from canvas_mcp.tools.peer_review_comments import register_peer_review_comment_tools
from canvas_mcp.tools.peer_reviews import register_peer_review_tools

posix_only = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows writes in place with a plain open()"
)
not_root = pytest.mark.skipif(
    sys.platform != "win32" and os.geteuid() == 0,
    reason="root can write a read-only file",
)


def _mode(path) -> int:
    return stat.S_IMODE(os.lstat(path).st_mode)


def _captured_tools(register):
    mcp = FastMCP("test")
    captured = {}
    original_tool = mcp.tool

    def capturing_tool(*args, **kwargs):
        decorator = original_tool(*args, **kwargs)

        def wrapper(fn):
            captured[fn.__name__] = fn
            return decorator(fn)

        return wrapper

    mcp.tool = capturing_tool
    register(mcp)
    return captured


@pytest.fixture
def permissive_umask():
    """umask 0: without an explicit mode, new files would be 0o666."""
    old = os.umask(0)
    try:
        yield
    finally:
        os.umask(old)


@pytest.fixture
def workdir(tmp_path, monkeypatch, permissive_umask):
    monkeypatch.chdir(tmp_path)
    return tmp_path


# Synthetic analytics in the shape PeerReviewAnalyzer.get_completion_analytics
# returns, so the real generate_report builds the Markdown and CSV reports.
ANALYTICS = {
    "summary": {
        "total_students_enrolled": 2,
        "students_with_submissions": 2,
        "total_reviews_assigned": 2,
        "reviews_completed": 1,
        "completion_rate_percent": 50.0,
        "students_all_complete": 1,
    },
    "completion_groups": {
        "none_complete": [{
            "student_id": 1,
            "student_name": "Student_aaaa1111",
            "assigned_count": 1,
            "completed_count": 0,
            "completion_rate": 0.0,
            "pending_reviews": [{"reviewee_name": "Student_bbbb2222", "reviewee_id": 2}],
        }],
        "partial_complete": [],
        "all_complete": [{
            "student_id": 2,
            "student_name": "Student_bbbb2222",
            "assigned_count": 1,
            "completed_count": 1,
            "completion_rate": 100.0,
            "pending_reviews": [],
        }],
    },
}
REPORT_CSV = (
    "student_id,student_name,assigned_count,completed_count,completion_rate,"
    "status,pending_reviews,priority_level\n"
    "1,Student_aaaa1111,1,0,0.0,none_complete,Student_bbbb2222 (2),urgent\n"
    "2,Student_bbbb2222,1,1,100.0,all_complete,,low"
)
DATASET = {
    "assignment_info": {"assignment_name": "Essay One"},
    "peer_reviews": [],
    "note": "Student_bbbb2222",
}
CSV_HEADER_LINE = (
    "review_id,reviewer_id,reviewer_name,reviewee_id,reviewee_name,"
    "comment_text,word_count,character_count,timestamp\r\n"
)
STUDENTS = [{"id": 9001, "name": "Test Person", "email": "test.person@example.edu"}]


async def _save_report(report_format: str, filename: str) -> str:
    """Run the tool through the real PeerReviewAnalyzer.generate_report; only
    the two Canvas reads underneath it are replaced. Markdown and CSV are the
    formats that write a file."""
    with patch(
        "canvas_mcp.tools.peer_reviews.get_course_id", new=AsyncMock(return_value="111")
    ), patch.object(
        PeerReviewAnalyzer,
        "get_completion_analytics",
        new=AsyncMock(return_value=json.loads(json.dumps(ANALYTICS))),
    ), patch.object(
        PeerReviewAnalyzer,
        "get_assignments",
        new=AsyncMock(return_value={"assignment_info": {"name": "Essay One", "id": 222}}),
    ):
        tool = _captured_tools(register_peer_review_tools)["generate_peer_review_report"]
        return await tool(
            "TEST 101", 222, report_format=report_format, save_to_file=True, filename=filename
        )


async def _save_dataset(output_format: str, filename: str = "dataset") -> str:
    analyzer = MagicMock()
    analyzer.get_peer_review_comments = AsyncMock(return_value=json.loads(json.dumps(DATASET)))
    with patch(
        "canvas_mcp.tools.peer_review_comments.get_course_id",
        new=AsyncMock(return_value="111"),
    ), patch(
        "canvas_mcp.tools.peer_review_comments.PeerReviewCommentAnalyzer",
        return_value=analyzer,
    ):
        tool = _captured_tools(register_peer_review_comment_tools)[
            "extract_peer_review_dataset"
        ]
        return await tool(
            "TEST 101", 222, output_format=output_format,
            include_analytics=False, filename=filename,
        )


async def _save_map() -> str:
    with patch(
        "canvas_mcp.tools.admin_tools.get_course_id", new=AsyncMock(return_value="111")
    ), patch(
        "canvas_mcp.tools.admin_tools.get_course_code", new=AsyncMock(return_value="TEST_101")
    ), patch(
        "canvas_mcp.tools.admin_tools.fetch_all_paginated_results",
        new=AsyncMock(return_value=STUDENTS),
    ):
        tool = _captured_tools(register_admin_tools)["create_student_anonymization_map"]
        return await tool("TEST 101")


# Each case: (writer coroutine factory, path relative to the work dir).
EXPORTS = {
    "report_markdown": (lambda: _save_report("markdown", "report.md"), "reports/report.md"),
    "report_csv": (lambda: _save_report("csv", "report.csv"), "reports/report.csv"),
    "dataset_json": (lambda: _save_dataset("json"), "exports/dataset.json"),
    "dataset_csv": (lambda: _save_dataset("csv"), "exports/dataset.csv"),
    "anonymization_map": (lambda: _save_map(), "local_maps/anonymization_map_TEST_101.csv"),
}

# Each tool's error text for a refused or failed write. All four tools return
# strings, so an error starts with "Error".
SAVE_ERROR_TEXT = {
    "report_markdown": "Error saving peer review report:",
    "report_csv": "Error saving peer review report:",
    "dataset_json": "Error in extract_peer_review_dataset:",
    "dataset_csv": "Error in extract_peer_review_dataset:",
    "anonymization_map": "Error creating anonymization map:",
}

OLD_EXPORT = "old export " * 500


def _seed_old_export(target) -> None:
    target.parent.mkdir(exist_ok=True)
    target.write_text(OLD_EXPORT, encoding="utf-8")


def _failing_replace(*args, **kwargs):
    raise PermissionError(13, "Permission denied")


def _assert_new_content(case: str, content: str) -> None:
    assert "old export" not in content
    if case == "report_markdown":
        assert content.startswith("# Peer Review Completion Report\n")
        assert "Student_aaaa1111 (ID: 1): Assigned to review Student_bbbb2222" in content
    elif case == "report_csv":
        assert content == REPORT_CSV
    elif case == "dataset_json":
        assert json.loads(content) == DATASET
    elif case == "dataset_csv":
        assert content == CSV_HEADER_LINE
    else:
        assert "Test Person" in content and "test.person@example.edu" in content


# --- shared helper -----------------------------------------------------------


@posix_only
def test_helper_creates_new_file_owner_only(tmp_path, permissive_umask):
    target = tmp_path / "new.txt"
    with open_private_text_file(target) as f:
        f.write("data")
    assert _mode(target) == 0o600
    assert target.read_text(encoding="utf-8") == "data"
    assert os.listdir(tmp_path) == ["new.txt"]


@posix_only
def test_helper_replaces_existing_file_instead_of_rewriting_it(tmp_path, permissive_umask):
    """A reader that opened the old file before the save keeps seeing the old
    data; the new data goes into a new owner-only file."""
    target = tmp_path / "old.txt"
    target.write_text(OLD_EXPORT, encoding="utf-8")
    target.chmod(0o644)

    with open(target, encoding="utf-8") as earlier_reader:
        with open_private_text_file(target) as f:
            f.write("new")
        assert earlier_reader.read() == OLD_EXPORT

    assert _mode(target) == 0o600
    assert target.read_text(encoding="utf-8") == "new"
    assert os.listdir(tmp_path) == ["old.txt"]


@posix_only
def test_helper_refuses_symlink_at_final_path(tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me", encoding="utf-8")
    victim.chmod(0o644)
    link = tmp_path / "link.txt"
    link.symlink_to(victim)

    with pytest.raises(OSError):
        with open_private_text_file(link) as f:
            f.write("new")

    assert victim.read_text(encoding="utf-8") == "keep me"
    assert _mode(victim) == 0o644
    assert link.is_symlink()
    assert sorted(os.listdir(tmp_path)) == ["link.txt", "victim.txt"]


@posix_only
@not_root
def test_helper_refuses_read_only_file(tmp_path):
    target = tmp_path / "old.txt"
    target.write_text(OLD_EXPORT, encoding="utf-8")
    target.chmod(0o400)

    with pytest.raises(PermissionError):
        with open_private_text_file(target) as f:
            f.write("new")

    assert target.read_text(encoding="utf-8") == OLD_EXPORT
    assert _mode(target) == 0o400
    assert os.listdir(tmp_path) == ["old.txt"]


@posix_only
def test_helper_saves_file_with_longest_allowed_name(tmp_path):
    # 255 bytes is the usual limit for one file name; the temporary file's
    # name must not grow with it.
    target = tmp_path / ("a" * 251 + ".txt")
    with open_private_text_file(target) as f:
        f.write("data")
    assert target.read_text(encoding="utf-8") == "data"
    assert os.listdir(tmp_path) == [target.name]


@posix_only
def test_helper_keeps_temporary_file_beside_bare_file_name(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    elsewhere = tmp_path / "system-temp"
    elsewhere.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setattr(tempfile, "tempdir", str(elsewhere))

    with open_private_text_file("report.csv") as f:
        f.write("data")
        assert len([n for n in os.listdir(work) if n.endswith(".tmp")]) == 1
        assert os.listdir(elsewhere) == []

    assert (work / "report.csv").read_text(encoding="utf-8") == "data"
    assert os.listdir(work) == ["report.csv"]


@posix_only
def test_helper_refuses_named_pipe_and_leaves_it(tmp_path):
    target = tmp_path / "export.csv"
    os.mkfifo(target)
    reader = os.open(target, os.O_RDONLY | os.O_NONBLOCK)
    try:
        with pytest.raises(OSError, match="Not a regular file"):
            with open_private_text_file(target) as f:
                f.write("new")
    finally:
        os.close(reader)
    assert stat.S_ISFIFO(os.lstat(target).st_mode)
    assert os.listdir(tmp_path) == ["export.csv"]


@posix_only
def test_helper_mode_does_not_depend_on_umask(tmp_path):
    target = tmp_path / "export.csv"
    old = os.umask(0o277)
    try:
        with open_private_text_file(target) as f:
            f.write("new")
    finally:
        os.umask(old)
    assert _mode(target) == 0o600


@posix_only
def test_helper_refuses_symlink_on_windows_path(tmp_path, monkeypatch):
    """The Windows branch, run here by patching sys.platform."""
    other = tmp_path / "other.csv"
    other.write_text("keep", encoding="utf-8")
    link = tmp_path / "export.csv"
    link.symlink_to(other)
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(OSError, match="symlink"):
        with open_private_text_file(link) as f:
            f.write("new")
    assert other.read_text(encoding="utf-8") == "keep"


def test_helper_writes_in_place_on_windows(tmp_path, monkeypatch):
    """The Windows path is a plain open(path, "w"): the same file is
    rewritten, so it keeps the access settings it had."""
    target = tmp_path / "old.txt"
    target.write_text(OLD_EXPORT, encoding="utf-8")
    before = os.stat(target)
    monkeypatch.setattr(sys, "platform", "win32")

    with open_private_text_file(target) as f:
        f.write("new")

    after = os.stat(target)
    assert (after.st_ino, after.st_mode) == (before.st_ino, before.st_mode)
    assert target.read_text(encoding="utf-8") == "new"
    assert os.listdir(tmp_path) == ["old.txt"]


@posix_only
def test_helper_error_while_writing_keeps_old_file(tmp_path):
    target = tmp_path / "old.txt"
    target.write_text(OLD_EXPORT, encoding="utf-8")

    with pytest.raises(RuntimeError):
        with open_private_text_file(target) as f:
            f.write("partial")
            raise RuntimeError("serialization failed")

    assert target.read_text(encoding="utf-8") == OLD_EXPORT
    assert os.listdir(tmp_path) == ["old.txt"]


@posix_only
def test_helper_failed_replace_keeps_old_file(tmp_path, monkeypatch):
    target = tmp_path / "old.txt"
    target.write_text(OLD_EXPORT, encoding="utf-8")
    monkeypatch.setattr(os, "replace", _failing_replace)

    with pytest.raises(PermissionError):
        with open_private_text_file(target) as f:
            f.write("new")

    assert target.read_text(encoding="utf-8") == OLD_EXPORT
    assert os.listdir(tmp_path) == ["old.txt"]


def test_helper_keeps_newline_and_encoding_settings(tmp_path):
    target = tmp_path / "rows.csv"
    with open_private_text_file(target, newline="") as f:
        f.write("a,b\r\nnaïve,é\r\n")
    assert target.read_bytes() == "a,b\r\nnaïve,é\r\n".encode()


# --- exporters ---------------------------------------------------------------


@posix_only
@pytest.mark.asyncio
@pytest.mark.parametrize("case", sorted(EXPORTS))
async def test_export_creates_owner_only_file(workdir, case):
    write, rel = EXPORTS[case]
    result = await write()

    target = workdir / rel
    assert target.is_file(), result
    assert not result.startswith("Error"), result
    if not case.startswith("report"):
        # The Markdown and CSV report returns are the report itself.
        assert str(target.resolve()) in result
    assert _mode(target) == 0o600
    assert os.listdir(target.parent) == [target.name]


@posix_only
@pytest.mark.asyncio
@pytest.mark.parametrize("case", sorted(EXPORTS))
async def test_export_replaces_existing_file_with_owner_only_file(workdir, case):
    write, rel = EXPORTS[case]
    target = workdir / rel
    _seed_old_export(target)
    target.chmod(0o644)

    with open(target, encoding="utf-8") as earlier_reader:
        result = await write()
        # The reader that already had the old export open does not see the
        # new data.
        assert earlier_reader.read() == OLD_EXPORT

    assert not result.startswith("Error"), result
    assert _mode(target) == 0o600
    _assert_new_content(case, target.read_bytes().decode("utf-8"))
    assert os.listdir(target.parent) == [target.name]


@posix_only
@pytest.mark.asyncio
@pytest.mark.parametrize("case", sorted(EXPORTS))
async def test_export_refuses_symlink_at_final_path(workdir, case):
    """A symlink to another file in the same folder passes the containment
    check, so only refusing it keeps that file from being replaced. The refusal
    is reported, in every format that writes a file."""
    write, rel = EXPORTS[case]
    target = workdir / rel
    target.parent.mkdir(exist_ok=True)
    victim = target.parent / "victim.txt"
    victim.write_text("keep me", encoding="utf-8")
    victim.chmod(0o644)
    target.symlink_to(victim.name)

    result = await write()

    assert result.startswith(SAVE_ERROR_TEXT[case]), result
    assert victim.read_text(encoding="utf-8") == "keep me"
    assert _mode(victim) == 0o644
    assert target.is_symlink()
    assert sorted(os.listdir(target.parent)) == sorted([target.name, "victim.txt"])


@posix_only
@pytest.mark.asyncio
@pytest.mark.parametrize("case", sorted(EXPORTS))
async def test_export_failed_replace_keeps_old_file(workdir, monkeypatch, case):
    """If the final replace fails, the tool reports its normal error, the old
    export is untouched and no temporary file is left behind."""
    write, rel = EXPORTS[case]
    target = workdir / rel
    _seed_old_export(target)
    monkeypatch.setattr(os, "replace", _failing_replace)

    result = await write()

    assert result.startswith(SAVE_ERROR_TEXT[case]), result
    assert target.read_text(encoding="utf-8") == OLD_EXPORT
    assert os.listdir(target.parent) == [target.name]


@posix_only
@pytest.mark.asyncio
async def test_anonymization_map_creates_private_folder(workdir):
    await _save_map()
    assert _mode(workdir / "local_maps") == 0o700


@posix_only
@pytest.mark.asyncio
async def test_anonymization_map_leaves_existing_folder_mode(workdir):
    maps_dir = workdir / "local_maps"
    maps_dir.mkdir()
    maps_dir.chmod(0o755)

    await _save_map()

    assert _mode(maps_dir) == 0o755
    assert _mode(maps_dir / "anonymization_map_TEST_101.csv") == 0o600
