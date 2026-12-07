"""Guard: course context codes are built only by course_context_code().

A raw ``f"course_{...}"`` accepts any string. ``get_course_id`` and a course
code both type as ``str``, so callers kept interpolating them into Canvas
context codes (``course_COMPSCI 161``, ``course_sis_course_id:...``). Canvas
context codes are ``course_<numeric id>``. ``course_context_code`` accepts
only a ``NumericCourseId``, which ``resolve_numeric_course_id`` and
``coerce_canvas_id`` return.

This walks every module under ``src/canvas_mcp``. An f-string whose first
piece is the literal ``course_`` is a violation unless it is inside
``course_context_code``.
"""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "canvas_mcp"
HELPER = "course_context_code"

# messaging.py on the parent of 39fbcf2 (PR 541) interpolated course_identifier.
PAST_INSTANCE = "39fbcf2~1:src/canvas_mcp/tools/messaging.py"


def _course_fstrings(tree: ast.AST) -> tuple[list[tuple[int, str]], list[int]]:
    """Return (violations, helper line numbers).

    A violation is an f-string whose first piece is the constant ``course_``
    and whose enclosing function is not ``course_context_code``.
    """
    violations: list[tuple[int, str]] = []
    helper_lines: list[int] = []

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.stack: list[str] = []

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Lambda(self, node: ast.Lambda) -> None:
            self.stack.append("<lambda>")
            self.generic_visit(node)
            self.stack.pop()

        def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
            if node.values and _starts_with_course_prefix(node):
                if self.stack and self.stack[-1] == HELPER:
                    helper_lines.append(node.lineno)
                else:
                    violations.append((node.lineno, ast.unparse(node)))
            self.generic_visit(node)

    Visitor().visit(tree)
    return violations, helper_lines


def _starts_with_course_prefix(node: ast.JoinedStr) -> bool:
    first = node.values[0]
    return isinstance(first, ast.Constant) and first.value == "course_"


def _violation_message(path: str, hits: list[tuple[int, str]]) -> str:
    lines = "\n".join(f"  {path}:{line}: {text}" for line, text in hits)
    return (
        "Build Canvas course context codes with course_context_code(), "
        "which accepts only a NumericCourseId from resolve_numeric_course_id() "
        'or coerce_canvas_id(). Raw f"course_{...}" is not allowed:\n'
        f"{lines}"
    )


def test_course_context_codes_go_through_the_helper() -> None:
    files = sorted(SRC.rglob("*.py"))
    assert files, f"no Python modules under {SRC}"
    helper_seen = False
    violations: list[str] = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        hits, helper_lines = _course_fstrings(tree)
        helper_seen = helper_seen or bool(helper_lines)
        if hits:
            violations.append(_violation_message(str(path.relative_to(SRC.parents[1])), hits))
    assert helper_seen, "course_context_code() must be the one place that builds course_"
    assert not violations, "\n".join(violations)


def test_synthetic_fstring_names_the_helper() -> None:
    tree = ast.parse(
        "def course_context_code(course_id):\n"
        '    return f"course_{course_id}"\n'
        "def send(course_identifier):\n"
        '    return f"course_{course_identifier}"\n'
    )
    hits, helper_lines = _course_fstrings(tree)
    assert helper_lines == [2]
    assert len(hits) == 1
    assert hits[0][0] == 4
    message = _violation_message("example.py", hits)
    assert "course_context_code()" in message
    assert "course_{course_identifier}" in message


def test_guard_flags_the_pre_541_messaging_interpolation() -> None:
    """The check fires on messaging.py as it was before PR 541 (39fbcf2)."""
    shown = subprocess.run(
        ["git", "show", PAST_INSTANCE],
        capture_output=True,
        check=False,
    )
    if shown.returncode != 0:
        pytest.skip(f"git history for {PAST_INSTANCE} is not in this checkout")
    tree = ast.parse(shown.stdout.decode())
    hits, _helper_lines = _course_fstrings(tree)
    assert hits, _violation_message(PAST_INSTANCE, hits)
    assert any("course_identifier" in text for _line, text in hits)
    assert "course_context_code()" in _violation_message(PAST_INSTANCE, hits)
