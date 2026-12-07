"""Grading tools read current grades before replacing them."""
from unittest.mock import AsyncMock, patch

import pytest
from fastmcp import Client, FastMCP

from canvas_mcp.core.existing_grades import existing_grade
from canvas_mcp.tools.assignments import register_educator_assignment_tools
from canvas_mcp.tools.rubrics import register_rubric_tools

# A zero Canvas's missing-submission policy entered before the student turned
# the work in late: no grader, and graded before submitted.
PLACEHOLDER_ZERO = {"score": 0, "grader_id": None, "late": True,
                    "graded_at": "2026-11-07T05:10:53Z", "submitted_at": "2026-11-08T14:00:00Z",
                    "grade_matches_current_submission": True}
TA_GRADE = {"score": 7, "grader_id": 42, "graded_at": "2026-11-09T10:00:00Z",
            "submitted_at": "2026-11-08T14:00:00Z", "grade_matches_current_submission": True}


class TestExistingGrade:
    def test_no_score_is_nothing_to_replace(self):
        assert existing_grade({"score": None, "workflow_state": "submitted"}) is None

    def test_a_person_s_grade_is_protected(self):
        grade = existing_grade(TA_GRADE)
        assert grade["replaceable"] is False
        assert "score 7, entered by a person" in grade["description"]

    def test_excused_is_protected(self):
        assert existing_grade({"excused": True, "score": None})["replaceable"] is False

    def test_canvas_score_from_before_the_current_submission_is_replaceable(self):
        grade = existing_grade({"score": 0, "grader_id": None, "grade_matches_current_submission": False})
        assert grade["replaceable"] is True
        assert "before the student's current submission" in grade["description"]

    @pytest.mark.parametrize("submission", [
        {**TA_GRADE, "grade_matches_current_submission": False},  # student resubmitted
        {**PLACEHOLDER_ZERO, "grader_id": 42},                    # a person's zero, then late work
    ])
    def test_a_person_s_grade_is_never_a_placeholder(self, submission):
        assert existing_grade(submission)["replaceable"] is False

    def test_missing_zero_with_no_submission_is_protected(self):
        # What lib/missing_policy_applicator.rb writes before anything is turned in.
        zero = {"score": 0, "grader_id": None, "grade_matches_current_submission": True,
                "late": False, "submitted_at": None, "workflow_state": "unsubmitted"}
        assert existing_grade(zero)["replaceable"] is False

    def test_zero_entered_before_late_work_is_replaceable(self):
        grade = existing_grade(PLACEHOLDER_ZERO)
        assert grade["replaceable"] is True
        assert "entered by Canvas" in grade["description"]
        assert "late submission" in grade["description"]

    @pytest.mark.parametrize("change", [
        {"late": False},                            # on time: a zero someone chose
        {"graded_at": "2026-11-09T00:00:00Z"},      # zero entered after the work arrived
        {"score": 3},                               # only zeros are placeholders
        {"graded_at": "2026-11-07T05:10:53"},       # no time zone: cannot be compared
    ])
    def test_other_scores_stay_protected(self, change):
        assert existing_grade({**PLACEHOLDER_ZERO, **change})["replaceable"] is False

    @pytest.mark.parametrize("grader", [None, -17, True, "42"])
    def test_only_a_positive_grader_id_is_a_person(self, grader):
        assert "entered by Canvas" in existing_grade({**TA_GRADE, "grader_id": grader})["description"]


def _records(by_user):
    async def fetch(endpoint, params=None, **kwargs):
        fetch.calls.append((endpoint, params))
        if isinstance(by_user, dict) and "error" in by_user:
            return by_user
        return [{"user_id": int(uid), "assignment_id": 2, **sub} for uid, sub in by_user.items()]
    fetch.calls = []
    return fetch


async def _run(tool, args, current, response=None):
    """Call a grading tool with these current grades; return (text, puts, reads)."""
    module = "assignments" if tool == "bulk_grade_submissions" else "rubrics"
    mcp = FastMCP("test")
    (register_educator_assignment_tools if module == "assignments" else register_rubric_tools)(mcp)
    assignment = {"use_rubric_for_grading": True, "rubric": [{"id": "a"}]}
    fetch = _records(current)
    with patch(f"canvas_mcp.tools.{module}.make_canvas_request", new_callable=AsyncMock) as req, \
         patch(f"canvas_mcp.tools.{module}.get_course_id", new_callable=AsyncMock, return_value="1"), \
         patch(f"canvas_mcp.tools.{module}.get_course_code", new_callable=AsyncMock, return_value="TEST"), \
         patch("canvas_mcp.core.existing_grades.fetch_all_paginated_results", side_effect=fetch):
        req.side_effect = lambda method, *a, **kw: (
            assignment if method == "get" else (response or {"score": 5, "grade": "5"}))
        async with Client(mcp) as client:
            result = await client.call_tool_mcp(tool, {"course_identifier": "1", "assignment_id": "2", **args})
    puts = [c for c in req.call_args_list if c.args[0] == "put"]
    return result.content[0].text, puts, fetch.calls


def _bulk(grades, **extra):
    return {"grades": grades, **extra}


class TestBulkGrading:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("dry_run", [False, True])
    async def test_a_grade_already_entered_stops_the_whole_run(self, dry_run):
        text, puts, _ = await _run("bulk_grade_submissions",
                                   _bulk({"3": {"grade": 9}, "4": {"grade": 8}}, dry_run=dry_run),
                                   {"3": {"score": None}, "4": TA_GRADE})
        assert puts == []
        assert "no grades were submitted" in text
        assert "User 4: score 7, entered by a person" in text
        assert "User 3" not in text
        assert "replace_existing=True" in text

    @pytest.mark.asyncio
    async def test_replace_existing_replaces_and_says_what(self):
        text, puts, _ = await _run("bulk_grade_submissions",
                                   _bulk({"3": {"grade": 9}, "4": {"grade": 8}}, replace_existing=True),
                                   {"3": {"score": None}, "4": TA_GRADE})
        assert len(puts) == 2
        assert "User 4: Graded (replaces score 7, entered by a person" in text

    @pytest.mark.asyncio
    async def test_placeholder_zero_is_graded_without_asking(self):
        text, puts, _ = await _run("bulk_grade_submissions", _bulk({"3": {"grade": 9}}),
                                   {"3": PLACEHOLDER_ZERO})
        assert len(puts) == 1
        assert "replaces score 0, entered by Canvas" in text

    @pytest.mark.asyncio
    async def test_dry_run_shows_the_replacement(self):
        text, puts, _ = await _run("bulk_grade_submissions", _bulk({"3": {"grade": 9}}, dry_run=True),
                                   {"3": PLACEHOLDER_ZERO})
        assert puts == []
        assert "Would grade with 9 points (replaces score 0, entered by Canvas" in text

    @pytest.mark.asyncio
    @pytest.mark.parametrize("current", [{"error": "HTTP error: 500"}, {"3": {"score": None}}])
    async def test_unreadable_or_missing_grade_stops_the_run(self, current):
        text, puts, _ = await _run("bulk_grade_submissions", _bulk({"3": {"grade": 9}, "4": {"grade": 8}}),
                                   current, )
        assert puts == []
        assert "no grades were submitted" in text

    @pytest.mark.asyncio
    async def test_reads_only_this_assignment_for_these_students(self):
        _, _, reads = await _run("bulk_grade_submissions", _bulk({"3": {"grade": 9}, "0004": {"grade": 8}}),
                                 {"3": {"score": None}, "4": {"score": None}})
        assert reads == [("/courses/1/students/submissions",
                          {"assignment_ids[]": ["2"], "student_ids[]": ["3", "0004"], "per_page": 100})]

    @pytest.mark.asyncio
    async def test_large_class_is_read_in_chunks_canvas_accepts(self):
        ids = [str(n) for n in range(1, 121)]
        text, puts, reads = await _run("bulk_grade_submissions",
                                       _bulk({u: {"grade": 9} for u in ids}, max_concurrent=50, rate_limit_delay=0),
                                       {u: {"score": None} for u in ids})
        assert [len(params["student_ids[]"]) for _, params in reads] == [100, 20]
        assert sum((params["student_ids[]"] for _, params in reads), []) == ids
        assert len(puts) == 120


class TestGradeWithRubric:
    ARGS = {"user_id": "3", "rubric_assessment": {"a": {"points": 5}}}

    @pytest.mark.asyncio
    async def test_a_grade_already_entered_is_not_replaced(self):
        text, puts, _ = await _run("grade_with_rubric", self.ARGS, {"3": TA_GRADE})
        assert puts == []
        assert "User 3: score 7, entered by a person" in text

    @pytest.mark.asyncio
    async def test_replace_existing_reports_what_it_replaced(self):
        text, puts, _ = await _run("grade_with_rubric", {**self.ARGS, "replace_existing": True},
                                   {"3": TA_GRADE})
        assert len(puts) == 1
        assert "Replaced: score 7, entered by a person" in text

    @pytest.mark.asyncio
    async def test_unreadable_grade_is_not_treated_as_empty(self):
        text, puts, _ = await _run("grade_with_rubric", self.ARGS, {"error": "HTTP error: 500"})
        assert puts == []
        assert "no assessment was submitted" in text
