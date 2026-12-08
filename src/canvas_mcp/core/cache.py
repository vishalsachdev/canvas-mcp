"""Course caching system for Canvas API."""

import asyncio
import re
import time
from collections.abc import Iterable, Mapping
from typing import Any

from .client import fetch_all_paginated_results, make_canvas_request
from .credentials import get_request_course_labels, is_http_request_active
from .logging import log_error, log_info
from .untrusted_content import fence_untrusted_inline
from .validation import (
    NumericCourseId,
    coerce_canvas_id,
    path_segment_error,
    validate_params,
)

# Global cache for course codes to IDs
course_code_to_id_cache: dict[str, str] = {}
id_to_course_code_cache: dict[str, str] = {}
# Every course from the last refresh as (id, course_code, name, sis_course_id),
# so resolve_numeric_course_id can also find a course by name or SIS ID.
CourseRecord = tuple[str, str, str, str]
course_records_cache: list[CourseRecord] = []

SIS_COURSE_PREFIX = "sis_course_id:"
# A SIS token is sent as one path segment, so nothing that could end the
# segment, start a query or fragment, or be decoded into one is allowed.
_SIS_TOKEN_FORBIDDEN = frozenset("/\\?#%")

# A lookup that misses re-reads the course list, but not more often than this:
# a model retrying a typo, or garbage input, must not page through /courses on
# every call. A miss within the window is answered from the cache.
REFRESH_ON_MISS_INTERVAL_SECONDS = 30.0
# time.monotonic() of the last successful refresh, and the refresh in flight,
# which concurrent misses share instead of each starting their own.
_last_refresh_at: float | None = None
_refresh_task: asyncio.Task[bool] | None = None


async def refresh_course_cache() -> bool:
    """Refresh the global course cache."""
    global course_code_to_id_cache, id_to_course_code_cache, course_records_cache
    global _last_refresh_at

    log_info("Refreshing course cache")
    courses = await fetch_all_paginated_results("/courses", {"per_page": 100})

    if isinstance(courses, dict) and "error" in courses:
        log_error("Error building course cache", error=courses.get("error"))
        return False

    # HTTP course metadata belongs to the requesting credential. Never publish
    # it into the process-wide stdio cache or its shared refresh state.
    if is_http_request_active():
        return isinstance(courses, list)

    # Build caches for bidirectional lookups
    course_code_to_id_cache = {}
    id_to_course_code_cache = {}
    course_records_cache = course_records(courses)

    for course in courses:
        course_id = str(course.get("id"))
        course_code = course.get("course_code")

        if course_code and course_id:
            course_code_to_id_cache[course_code] = course_id
            id_to_course_code_cache[course_id] = course_code

    _last_refresh_at = time.monotonic()
    log_info(f"Cached {len(course_code_to_id_cache)} course codes")
    return True


def _refresh_in_flight(loop: asyncio.AbstractEventLoop) -> asyncio.Task[bool] | None:
    """The refresh that is still running on ``loop``, if there is one."""
    task = _refresh_task
    if task is not None and not task.done() and task.get_loop() is loop:
        return task
    return None


def _start_refresh(loop: asyncio.AbstractEventLoop) -> asyncio.Task[bool]:
    """Start a course-cache refresh and record it for concurrent misses to share."""
    global _refresh_task
    task = loop.create_task(refresh_course_cache())
    _refresh_task = task
    return task


async def _refresh_after_miss() -> bool:
    """Refresh the course cache because a lookup missed; False if that failed.

    A refresh already in flight is shared, and none is made when one
    succeeded within ``REFRESH_ON_MISS_INTERVAL_SECONDS``: the cache is then
    as current as a new read would make it, so a repeated miss costs nothing.
    """
    loop = asyncio.get_running_loop()
    task = _refresh_in_flight(loop)
    if task is None:
        if (
            _last_refresh_at is not None
            and time.monotonic() - _last_refresh_at < REFRESH_ON_MISS_INTERVAL_SECONDS
        ):
            return True
        task = _start_refresh(loop)
    # Shielded so a caller that is cancelled does not cancel the refresh the
    # other callers are waiting on.
    return await asyncio.shield(task)


def _match_cached(identifier: str) -> tuple[str | None, str | None]:
    """Match ``identifier`` against the cache: the course list once there is one.

    ``course_code_to_id_cache`` also holds codes that ``get_course_code``
    fetched for courses outside the caller's list (a past course looked up by
    ID). Once the list is cached it alone decides, or a foreign course that
    reuses a code (schools often reuse ``COMPSCI 161`` every term) would make the
    caller's own course ambiguous. The code map is used only before the first
    successful refresh.
    """
    if course_records_cache:
        return _match_course(identifier, course_records_cache)
    return _match_course(identifier, (), course_code_to_id_cache)


@validate_params
async def get_course_id(course_identifier: str | int) -> str:
    """Get course ID from either course code or ID, with caching.

    Args:
        course_identifier: The course identifier, which can be:
                          - A course code (e.g., 'badm_554_120251_246794')
                          - A numeric course ID (as string or int)
                          - A SIS ID format (e.g., 'sis_course_id:xxx')

    A course code (spaces allowed), name or bare SIS ID of one of the caller's
    courses resolves as in ``resolve_numeric_course_id``. Explicit
    ``sis_course_id:`` forms pass through; code needing a numeric result
    should use ``resolve_numeric_course_id`` instead.

    Returns:
        The course ID as a string

    Raises:
        ValueError: before any target request, when the identifier matches
            more than one of the caller's courses, matches none of them (with
            "Did you mean" suggestions for a partial name or code), or the
            course list could not be loaded at all.
    """
    global course_code_to_id_cache, id_to_course_code_cache

    # Convert to string for consistent handling
    course_str = str(course_identifier)

    # If it looks like a numeric ID
    if course_str.isdigit():
        return course_str

    # If it's a SIS ID format
    if course_str.startswith("sis_course_id:"):
        return _pass_through(course_str)

    if is_http_request_active():
        courses = await fetch_all_paginated_results("/courses", {"per_page": 100})
        if isinstance(courses, list):
            found, error = match_course(course_str, courses)
            if error is not None:
                raise ValueError(error)
            if found is not None:
                return found
        if not isinstance(courses, list):
            raise ValueError(
                f"Could not find course {course_str}: your course list could not be loaded from Canvas."
            )
        return _unresolved_course(course_str, course_records(courses))

    # One of the caller's courses by code (spaces allowed, as in 'COMPSCI
    # 161'), name or SIS ID, ignoring case and whitespace differences. On a
    # miss the course list is re-read once (shared and rate-limited, see
    # _refresh_after_miss) and searched again. An ambiguous match is not
    # retried; it is refused before any target request.
    found, ambiguous = _match_cached(course_str)
    if found is None and ambiguous is None:
        if not await _refresh_after_miss() and not course_records_cache:
            raise ValueError(
                f"Could not find course {course_str}: your course list could not be loaded from Canvas."
            )
        found, ambiguous = _match_cached(course_str)
    if ambiguous is not None:
        # Refuse ambiguity rather than reinterpret it as a SIS target.
        raise ValueError(ambiguous)
    if found is not None:
        return found

    return _unresolved_course(course_str)


def _course_suggestions(identifier: str, records: Iterable[CourseRecord]) -> str | None:
    """Suggest partial name/code matches for a refusal, never resolve them."""
    identifier = identifier.strip()
    key = _alias_key(identifier)
    if len(key.replace(" ", "")) < 3:
        return None
    candidates = {
        course_id: (code, name)
        for course_id, code, name, _ in records
        if key in _alias_key(code) or key in _alias_key(name)
    }
    if not candidates:
        return None
    choices = []
    for course_id in sorted(candidates, key=int)[:5]:  # IDs are digits (course_records)
        code, name = candidates[course_id]
        choices.append(
            f'{fence_untrusted_inline(code, "course code")} '
            f'"{fence_untrusted_inline(name, "course name")}" (ID {course_id})'
        )
    if len(candidates) > 5:
        choices.append(f"{len(candidates) - 5} more")
    return (
        f"Could not find course {identifier}. Did you mean: {'; '.join(choices)}? "
        "Pass that course ID or its exact code or name."
    )


def _unresolved_course(
    identifier: str, records: Iterable[CourseRecord] | None = None,
) -> str:
    """Refuse an unknown alias before a caller can construct a target path."""
    identifier = identifier.strip()
    suggestion = _course_suggestions(
        identifier, course_records_cache if records is None else records,
    )
    if suggestion:
        raise ValueError(suggestion)
    _pass_through(identifier)  # Preserve the path-segment safety refusal.
    raise ValueError(
        f"Could not find course {identifier} among your Canvas courses. "
        "Use a course code or name from list_courses, or a numeric Canvas course ID."
    )


def _pass_through(identifier: str) -> str:
    """Return an unresolved course identifier, refusing one that is not one path segment.

    Callers interpolate the result into ``/courses/{id}/...``. A value carrying a
    path delimiter would retarget that request, so it is refused (ValueError, as
    for an ambiguous alias) before any request is made. A course that matched by
    code or name never reaches here: it resolved to its numeric ID.
    """
    error = path_segment_error("course_identifier", identifier)
    if error:
        raise ValueError(error)
    return identifier


async def get_course_code(course_id: str | int) -> str | None:
    """Get course code from ID, with caching."""
    global id_to_course_code_cache, course_code_to_id_cache

    course_id = str(course_id)

    # If it's already a code-like string with underscores
    if "_" in course_id:
        return course_id

    if is_http_request_active():
        labels = get_request_course_labels()
        if labels is not None and course_id in labels:
            return labels[course_id]
        response = await make_canvas_request("get", f"/courses/{course_id}")
        if isinstance(response, dict) and "error" not in response:
            http_code = response.get("course_code") or course_id
            if labels is not None:
                labels[course_id] = http_code
            return http_code
        return course_id

    # If it's in our cache, return the code
    if course_id in id_to_course_code_cache:
        return id_to_course_code_cache[course_id]

    # Try to refresh cache if it's not there
    if not id_to_course_code_cache:
        await refresh_course_cache()
        if course_id in id_to_course_code_cache:
            return id_to_course_code_cache[course_id]

    # If we can't find a code, try to fetch the course directly
    response = await make_canvas_request("get", f"/courses/{course_id}")
    if "error" not in response and "course_code" in response:
        code: str | None = response.get("course_code", "")
        # Update our cache
        if code:
            id_to_course_code_cache[course_id] = code
            # setdefault: a course outside the caller's list (a past
            # quarter's COMPSCI 161, say) must not take over a code that
            # already names one of the caller's own courses.
            course_code_to_id_cache.setdefault(code, course_id)
        return code

    # Last resort, return the ID
    return course_id


def course_records(courses: Iterable[Any]) -> list[CourseRecord]:
    """Canvas course objects as the records ``resolve_numeric_course_id`` matches."""
    records: list[CourseRecord] = []
    for course in courses:
        if not isinstance(course, dict):
            continue
        course_id = coerce_canvas_id(course.get("id", ""))
        if course_id is None:
            continue
        records.append((
            course_id,
            str(course.get("course_code") or ""),
            str(course.get("name") or ""),
            str(course.get("sis_course_id") or ""),
        ))
    return records


def _alias_key(value: object) -> str:
    """A course alias compared case-insensitively, normalizing whitespace."""
    return " ".join(str(value).split()).casefold()


def _match_course(
    identifier: str,
    records: Iterable[CourseRecord],
    codes: Mapping[str, str] | None = None,
) -> tuple[str | None, str | None]:
    """Find the one course whose course code, SIS ID or name is ``identifier``.

    Returns ``(course_id, None)`` for a single course, ``(None, error)`` when
    more than one course matches, and ``(None, None)`` when nothing matches.
    Every alias kind counts the same: a value that is one course's code and
    another's name is ambiguous, never silently the code's course, since a
    write tool would then act in a course the caller may not have meant (an
    instructor can set a course code to anything).
    """
    key = _alias_key(identifier)
    records = list(records)
    matches: set[str] = set()
    for course_id, code, name, sis in records:
        if code and _alias_key(code) == key:
            matches.add(course_id)
        if sis and key in (_alias_key(sis), _alias_key(SIS_COURSE_PREFIX + sis)):
            matches.add(course_id)
        if name and _alias_key(name) == key:
            matches.add(course_id)
    for code, cached_id in (codes or {}).items():
        numeric = coerce_canvas_id(cached_id)
        if numeric is not None and _alias_key(code) == key:
            matches.add(numeric)
    if len(matches) == 1:
        return next(iter(matches)), None
    if matches:
        ids = ", ".join(sorted(matches, key=int))
        labels = ", ".join(sorted({
            fence_untrusted_inline(code, "course code")
            for course_id, code, _, _ in records if course_id in matches and code
        }))
        return None, (
            f"Could not find course {identifier}: it matches more than one of "
            f"your courses (IDs {ids}; course codes: {labels or 'unavailable'}). "
            "Pass the numeric Canvas course ID."
        )
    return None, None


def match_course(identifier: str, courses: Iterable[Any]) -> tuple[str | None, str | None]:
    """Match ``identifier`` against the given Canvas course objects only.

    Same rules as ``resolve_numeric_course_id`` (course code, SIS ID with or
    without the ``sis_course_id:`` prefix, or name; case and whitespace differences
    ignored; more than one course is an error), with no request.
    Returns ``(None, None)`` on a miss so the caller can word that itself.
    """
    return _match_course(str(identifier).strip(), course_records(courses))


def is_safe_sis_course_form(identifier: str) -> bool:
    """True for ``sis_course_id:<token>`` whose token is one plain path segment."""
    if not identifier.startswith(SIS_COURSE_PREFIX):
        return False
    token = identifier[len(SIS_COURSE_PREFIX):]
    return (
        bool(token)
        and ".." not in token
        and not any(
            ch in _SIS_TOKEN_FORBIDDEN or ch.isspace() or not ch.isprintable()
            for ch in token
        )
    )


def _lookup_failure_reason(error: object) -> str:
    """Keep untrusted Canvas lookup response bodies out of diagnostics."""
    text = str(error)
    status = re.match(r"HTTP error: (\d{3})(?!\d)", text)
    if status:
        return f"HTTP {status.group(1)}"
    return fence_untrusted_inline(text.strip()[:200] or "no detail", "Canvas error")


async def resolve_numeric_course_id(
    course_identifier: str | int,
    *,
    courses: Iterable[Any] | None = None,
) -> tuple[NumericCourseId | None, str | None]:
    """Resolve any accepted course identifier to a numeric Canvas course ID.

    Returns ``(course_id, None)`` or ``(None, error)``; the error always
    starts with ``Could not find course``. Unlike ``get_course_id`` this never
    hands back an unresolved string, so its result is safe in a request path,
    a ``course_<id>`` context code, or a numeric comparison.

    - A numeric ID is returned unchanged, with no request.
    - ``sis_course_id:<token>`` naming a course already cached (or in
      ``courses``) resolves locally. Otherwise it is looked up with
      ``GET /courses/<form>``, but only when the token is a single plain path
      segment (no ``/``, backslash, ``?``, ``#``, ``%``, ``..``, whitespace or
      control characters). Any other SIS form is refused without a request.
    - Anything else (a course code such as ``COMPSCI 161``, a course name, or
      a bare SIS ID) is matched case-insensitively, ignoring whitespace
      differences, against the caller's courses; a value that names more than
      one course, under any alias, is refused. A miss lists partial matches as
      "Did you mean" suggestions but never resolves one. On a miss the course list is
      re-read and searched again, whether the cache was cold or warm, unless
      it was read within ``REFRESH_ON_MISS_INTERVAL_SECONDS``. The identifier
      is never sent to Canvas.

    Args:
        course_identifier: The identifier the caller gave.
        courses: Canvas course objects to match against instead of the course
            cache; no refresh is made. Numeric and SIS forms behave as above.
    """
    raw = str(course_identifier).strip()
    not_found = f"Could not find course {raw}"
    not_listed = (
        f"{not_found} among your Canvas courses. Use a course code or name from "
        "list_courses, or a numeric Canvas course ID."
    )
    if not raw:
        return None, not_listed

    numeric = coerce_canvas_id(raw)
    if numeric is not None:
        return numeric, None

    # No shared aliases, throttling or in-flight tasks in HTTP mode: each
    # request must resolve against the courses visible to its own credential.
    if courses is None and is_http_request_active():
        response = await fetch_all_paginated_results("/courses", {"per_page": 100})
        if not isinstance(response, list):
            return None, f"{not_found}: your course list could not be loaded from Canvas."
        courses = response

    if raw.startswith(SIS_COURSE_PREFIX):
        # A course already listed is found by its SIS ID with no request; the
        # token is not sent then, so it needs no path check.
        local, error = match_course(raw, courses) if courses is not None else _match_cached(raw)
        if local is not None or error:
            return _adopt_course_id(local, error)
        if not is_safe_sis_course_form(raw):
            return None, (
                f"{not_found}: the value after sis_course_id: must be a single "
                "SIS ID without slashes, backslashes, ?, #, %, .. or spaces."
            )
        course = await make_canvas_request("get", f"/courses/{raw}")
        if not isinstance(course, dict) or "error" in course:
            detail = course.get("error") if isinstance(course, dict) else course
            return None, f"{not_found}: {_lookup_failure_reason(detail)}"
        found = coerce_canvas_id(course.get("id", ""))
        return (found, None) if found is not None else (None, not_found)

    if courses is not None:
        records = course_records(courses)
        matched, error = _match_course(raw, records)
        if matched is not None or error:
            return _adopt_course_id(matched, error)
        return None, _course_suggestions(raw, records) or not_listed

    matched, error = _match_cached(raw)
    if matched is not None or error:
        return _adopt_course_id(matched, error)
    if not await _refresh_after_miss() and not course_records_cache:
        return None, f"{not_found}: your course list could not be loaded from Canvas."
    matched, error = _match_cached(raw)
    if matched is not None or error:
        return _adopt_course_id(matched, error)
    return None, _course_suggestions(raw, course_records_cache) or not_listed


def _adopt_course_id(
    course_id: str | None, error: str | None
) -> tuple[NumericCourseId | None, str | None]:
    """Return a matched id only when ``coerce_canvas_id`` accepts it."""
    if course_id is None:
        return None, error
    numeric = coerce_canvas_id(course_id)
    if numeric is None:
        return None, error or f"Could not find course {course_id}"
    return numeric, error
