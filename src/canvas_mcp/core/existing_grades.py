"""Grades a write would replace, found before the write is sent.

A PUT to a submission replaces whatever score is there. Before this check the
grading tools never read it, so a bulk run silently replaced grades a TA or
instructor had already entered. Canvas also enters scores of its own, with
no grader: the missing-submission policy records a zero
(lib/missing_policy_applicator.rb). Once the student then submits, that zero
is a placeholder waiting to be graded, so it may be replaced. Anything else,
and anything a person entered, needs the caller to say so.
"""
from datetime import datetime
from typing import Any

from .client import fetch_all_paginated_results

# Canvas refuses more than Api::MAX_PER_PAGE (100) student_ids[] per request
# with 400 "too many students" (submissions_api_controller.rb); chunk instead.
STUDENTS_PER_READ = 100


def _instant(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


def _entered_by_person(submission: dict[str, Any]) -> bool:
    """A positive grader_id is a person; null or negative (a quiz) is Canvas."""
    grader = submission.get("grader_id")
    return isinstance(grader, int) and not isinstance(grader, bool) and grader > 0


def _placeholder_reason(submission: dict[str, Any]) -> str | None:
    """Why Canvas's own score may be replaced, or None if it may not."""
    if _entered_by_person(submission):
        return None
    if submission.get("grade_matches_current_submission") is False:
        return "it was entered before the student's current submission"
    graded = _instant(submission.get("graded_at"))
    submitted = _instant(submission.get("submitted_at"))
    if (submission.get("score") == 0 and submission.get("late") is True
            and graded and submitted and graded < submitted):
        return "it is a zero entered before this late submission arrived"
    return None


def existing_grade(submission: dict[str, Any]) -> dict[str, Any] | None:
    """Describe the grade a write would replace, or None if there is none."""
    if submission.get("excused") is True:
        return {"description": "excused", "replaceable": False}
    score = submission.get("score")
    if score is None:
        return None
    by = "a person" if _entered_by_person(submission) else "Canvas"
    graded_at = submission.get("graded_at")
    description = f"score {score}, entered by {by}" + (f" at {graded_at}" if graded_at else "")
    reason = _placeholder_reason(submission)
    if reason:
        description += f"; replaceable because {reason}"
    return {"description": description, "replaceable": reason is not None}


async def read_existing_grades(
    course_id: str | int, assignment_id: str, user_ids: list[str]
) -> dict[str, dict[str, Any] | None] | str:
    """Map each user id to the grade a write would replace.

    Returns an error string when the current grades cannot be read, or when
    Canvas returns no submission for a student, so a caller never treats an
    unread grade as an empty one.
    """
    records: list[Any] = []
    for start in range(0, len(user_ids), STUDENTS_PER_READ):
        page = await fetch_all_paginated_results(
            f"/courses/{course_id}/students/submissions",
            {"assignment_ids[]": [assignment_id],
             "student_ids[]": user_ids[start:start + STUDENTS_PER_READ], "per_page": 100},
        )
        if not isinstance(page, list):
            return "Could not read the current grades"
        records.extend(page)
    # IDs are validated digit strings; int() drops any leading zeros.
    by_user = {
        str(r.get("user_id")): r for r in records
        if isinstance(r, dict) and str(r.get("assignment_id")) == str(int(assignment_id))
    }
    unread = [uid for uid in user_ids if str(int(uid)) not in by_user]
    if unread:
        return "Canvas returned no submission for user " + ", ".join(unread)
    return {uid: existing_grade(by_user[str(int(uid))]) for uid in user_ids}


def refusal(existing: dict[str, dict[str, Any] | None]) -> str | None:
    """The refusal for grades that need replace_existing, or None."""
    blocked = [(uid, g) for uid, g in existing.items() if g and not g["replaceable"]]
    if not blocked:
        return None
    lines = [f"  User {uid}: {g['description']}" for uid, g in blocked]
    return (
        "Error: these students already have a grade, and no grades were submitted:\n"
        + "\n".join(lines)
        + "\nAsk the instructor whether to replace them. If so, call again with "
        "replace_existing=True."
    )


def replacement_note(grade: dict[str, Any] | None) -> str:
    return f" (replaces {grade['description']})" if grade else ""
