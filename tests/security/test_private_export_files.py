"""Local exports of student data are written as owner-only (0o600) files.

Covers the shared helper and the three exporters that use it:
generate_peer_review_report, extract_peer_review_dataset and
create_student_anonymization_map. Windows has no permission bits, so the
mode checks and the symlink checks are POSIX-only.
"""

import json
import os
import stat
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastmcp import FastMCP

from canvas_mcp.core.private_files import open_private_text_file
from canvas_mcp.tools.admin_tools import register_admin_tools
from canvas_mcp.tools.peer_review_comments import register_peer_review_comment_tools
from canvas_mcp.tools.peer_reviews import register_peer_review_tools

posix_only = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no POSIX permission bits or O_NOFOLLOW"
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


REPORT_TEXT = "# Peer review report\nStudent_aaaa1111 completed 2 of 3\n"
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


async def _save_report(filename: str = "report.md") -> str:
    analyzer = MagicMock()
    analyzer.generate_report = AsyncMock(return_value={"report": REPORT_TEXT})
    with patch(
        "canvas_mcp.tools.peer_reviews.get_course_id", new=AsyncMock(return_value="111")
    ), patch("canvas_mcp.tools.peer_reviews.PeerReviewAnalyzer", return_value=analyzer):
        tool = _captured_tools(register_peer_review_tools)["generate_peer_review_report"]
        # JSON format: the markdown and CSV returns do not show saved_to or
        # save_error, so only JSON lets the test see the save outcome.
        return await tool(
            "TEST 101", 222, report_format="json", save_to_file=True, filename=filename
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
    "report": (lambda: _save_report(), "reports/report.md"),
    "dataset_json": (lambda: _save_dataset("json"), "exports/dataset.json"),
    "dataset_csv": (lambda: _save_dataset("csv"), "exports/dataset.csv"),
    "anonymization_map": (lambda: _save_map(), "local_maps/anonymization_map_TEST_101.csv"),
}

# Each tool's existing error text for a failed write.
SAVE_ERROR_TEXT = {
    "report": "Failed to save file:",
    "dataset_json": "Error in extract_peer_review_dataset:",
    "dataset_csv": "Error in extract_peer_review_dataset:",
    "anonymization_map": "Error creating anonymization map:",
}


# --- shared helper -----------------------------------------------------------


@posix_only
def test_helper_creates_new_file_owner_only(tmp_path, permissive_umask):
    target = tmp_path / "new.txt"
    with open_private_text_file(target) as f:
        f.write("data")
    assert _mode(target) == 0o600
    assert target.read_text(encoding="utf-8") == "data"


@posix_only
def test_helper_tightens_existing_file_before_writing(tmp_path, permissive_umask):
    target = tmp_path / "old.txt"
    target.write_text("old contents that are longer than the new ones", encoding="utf-8")
    target.chmod(0o644)

    f = open_private_text_file(target)
    try:
        # Before any data is written the file is already private and empty.
        assert _mode(target) == 0o600
        assert target.read_bytes() == b""
        f.write("new")
    finally:
        f.close()

    assert _mode(target) == 0o600
    assert target.read_text(encoding="utf-8") == "new"


@posix_only
def test_helper_refuses_symlink_at_final_path(tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me", encoding="utf-8")
    victim.chmod(0o644)
    link = tmp_path / "link.txt"
    link.symlink_to(victim)

    with pytest.raises(OSError):
        open_private_text_file(link)

    assert victim.read_text(encoding="utf-8") == "keep me"
    assert _mode(victim) == 0o644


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
    assert str(target.resolve()) in result
    assert _mode(target) == 0o600


@posix_only
@pytest.mark.asyncio
@pytest.mark.parametrize("case", sorted(EXPORTS))
async def test_export_tightens_and_overwrites_existing_file(workdir, case):
    write, rel = EXPORTS[case]
    target = workdir / rel
    target.parent.mkdir(exist_ok=True)
    target.write_text("x" * 5000, encoding="utf-8")
    target.chmod(0o644)

    result = await write()

    assert str(target.resolve()) in result
    assert _mode(target) == 0o600
    content = target.read_bytes().decode("utf-8")
    assert "x" * 10 not in content
    if case == "report":
        assert content == REPORT_TEXT
    elif case == "dataset_json":
        assert json.loads(content) == DATASET
    elif case == "dataset_csv":
        assert content == CSV_HEADER_LINE
    else:
        assert "Test Person" in content and "test.person@example.edu" in content


@posix_only
@pytest.mark.asyncio
@pytest.mark.parametrize("case", sorted(EXPORTS))
async def test_export_refuses_symlink_at_final_path(workdir, case):
    """A symlink to another file in the same folder passes the containment
    check, so only refusing to follow it keeps that file from being replaced."""
    write, rel = EXPORTS[case]
    target = workdir / rel
    target.parent.mkdir(exist_ok=True)
    victim = target.parent / "victim.txt"
    victim.write_text("keep me", encoding="utf-8")
    victim.chmod(0o644)
    target.symlink_to(victim.name)

    result = await write()

    assert SAVE_ERROR_TEXT[case] in result
    assert victim.read_text(encoding="utf-8") == "keep me"
    assert _mode(victim) == 0o644
    assert target.is_symlink()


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
