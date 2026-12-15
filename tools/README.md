# Canvas MCP Tools Documentation

This document provides a comprehensive overview of all tools available in the Canvas MCP Server, organized by audience and functionality.

## Table of Contents

- [Student Tools](#student-tools)
- [Educator Tools](#educator-tools)
- [Shared Tools](#shared-tools-both-students--educators)
- [Developer Tools](#developer-tools)
- [Tool Usage Guidelines](#tool-usage-guidelines)

---

## Student Tools

These tools provide students with personal academic tracking and organization capabilities using Canvas API's "self" endpoints.

### Self-Identity

Available under **every** role profile (student, educator, all) — these describe only the authenticated caller, so they need no roster permission.

#### `get_my_profile`
Get your own Canvas identity.

**Parameters:** none

**Example:**
```
"Who am I in Canvas?"
"What's my Canvas user ID?"
```

**Returns:** Your Canvas user ID, name, and login ID. `primary_email` and `sis_user_id` are deliberately omitted — neither is needed to identify you to other tools, and both are needlessly sensitive in a transcript.

---

#### `get_my_enrollments`
List the courses **you** are enrolled in, with your role in each.

**Parameters:**
- `include_concluded` (optional): Also include concluded/completed courses (default `false` = active only)

**Example:**
```
"What courses am I in?"
"Am I a student or a TA in BADM 350?"
```

**Returns:** Course code, name, ID, and your role(s) per course. Reports **all** roles when you hold more than one enrollment in a course (e.g. TA and student).

Use this — not [`check_enrollment`](#check_enrollment) — for any question about your own enrollment. `check_enrollment` reads the course roster, which requires roster-admin rights your token probably does not have.

---

### Personal Organization

#### `get_my_upcoming_assignments`
Get your upcoming assignments across all enrolled courses.

**Parameters:**
- `days` (optional): Number of days to look ahead (default: 7)

**Example:**
```
"What assignments do I have due this week?"
"Show me what's due in the next 3 days"
```

**Returns:** List of assignments due within timeframe, sorted by due date, with submission status.

---

#### `get_my_todo_items`
Get your Canvas TODO list including assignments, quizzes, and discussions.

**Example:**
```
"Show me my Canvas TODO list"
"What do I need to do?"
```

**Returns:** All items requiring your attention with due dates and course information.

---

#### `get_my_submission_status`
Check your submission status across assignments.

**Parameters:**
- `course_identifier` (optional): Specific course code or ID to filter

**Example:**
```
"Have I submitted everything?"
"Show me my submission status for BADM 350"
"What haven't I turned in yet?"
```

**Returns:** Submitted assignments, Canvas-flagged missing work, external-tool assignments, and items with no Canvas submission recorded. The last group distinguishes graded, excused, and no-online-submission-required work from work not yet submitted; a missing timestamp alone does not mean work is missing. An all-course check names any courses it could not check and marks the results as partial. If no courses could be checked, it returns an error.

---

#### `get_my_submission`
View your own submission for a single assignment, including how many attempts
you have used and any instructor comments.

**Parameters:**
- `course_identifier` (required): Course code or Canvas ID
- `assignment_id` (required): Canvas assignment ID

**Example:**
```
"Did my essay for BADM 350 go through?"
"How many attempts do I have left on assignment 4821?"
```

**Returns:** Status, submitted time, due and lock dates, attempts used vs allowed,
grade if any, and submission comments.

---

### What's New (cross-course feed)

#### `list_my_announcements`
List announcements across **all** your active courses in one call, newest first.
Cross-course by design: for one course's full announcement history use the shared
[`list_announcements`](#list_announcements) tool instead.

**Parameters:**
- `course_identifier` (optional): Course code or Canvas ID to show only that course (omit it for every course; a blank value is refused rather than treated as "all")
- `start_date` (optional): Earliest post date, `YYYY-MM-DD`, `MM/DD/YYYY` or ISO 8601 (default: 14 days before `end_date`)
- `end_date` (optional): Latest post date (default: now). Date-only values are whole days in your Canvas
  account's time zone (Canvas applies the day boundaries); ISO timestamps are exact
- `limit` (optional): Maximum announcements to show, 1-200 (default 50)
- `preview_chars` (optional): Body preview length, 0-2000 (default 400; `0` = titles only). A shortened preview says so and names `get_discussion_topic_details`, which reads the whole announcement

**Example:**
```
"What did my professors announce this week?"
"Show announcements from BADM 350 since September 1"
```

**Returns:** Course code, post date, unread flag, author, title and a plain-text body
preview (all Canvas-authored text fenced as untrusted). Canvas silently omits courses
you cannot read, so an empty answer for a numeric course ID that is not among your
active courses says it may also mean you have no access. Announcements Canvas returns
for courses that were not asked for are not shown (a warning counts them). If a request
fails (for example a Canvas server error), the announcements that did load are shown
with a warning that results may be incomplete. Timestamps, IDs, counts and links that
are not in the expected form are reported as unknown or fenced, never printed as they came.

---

#### `get_my_activity_stream`
Your recent Canvas activity across all active courses: the dashboard "Recent Activity"
feed, grouped by kind. Reading it does not mark anything read. Group activity and inbox
messages not tied to a course are not included (Canvas limits the feed to active courses).

**Parameters:**
- `item_type` (optional): `all` (default), `announcements`, `discussions`, `conversations`,
  `submissions` (grades and submission comments) or `notifications`
- `limit` (optional): Maximum items to show, 1-200 (default 30)
- `include_summary` (optional): Also show per-kind total and unread counts (default `true`)
- `preview_chars` (optional): Preview length per item, 0-2000 (default 300)

**Example:**
```
"What's new in Canvas?"
"Did I get any new grades or feedback?"
```

**Returns:** Per-kind counts with unread totals, then the newest items grouped as
announcements, discussions, inbox conversations, grades & submission comments,
notifications and other activity. With data anonymization on (the default), names and
contact details inside this feed are pseudonymised like any other `/users/...` response.
#### `list_calendar_events`
Your Canvas calendar in date order: course events, events on your personal
calendar, group events, and assignment due dates.

**Parameters:**
- `start_date` / `end_date` (optional): `YYYY-MM-DD`, or ISO 8601 with an offset or `Z`
  (default: today through `days` days ahead; whole days, so today's all-day events
  and notes are included). A date-time without an offset is read in the configured
  `TIMEZONE`, and refused when none is set. The window may span at most 366 days.
- `days` (optional): Look-ahead when `end_date` is omitted (default 14, max 366)
- `course_identifier` (optional): Only one course's calendar
- `event_type` (optional): `event`, `assignment`, or `all` (default)
- `include_descriptions` (optional): Include event descriptions

**Example:**
```
"What's on my calendar this week?"
"When is the CS 161 midterm?"
```

**Returns:** Each entry's time, calendar, location and event or assignment ID.
Covers every active course, your personal calendar and your groups; Canvas
accepts at most 10 calendars per request, so larger sets are fetched in batches.
Groups from courses that are no longer active are skipped (Canvas refuses them),
and groups are fetched in their own batches so one refused group cannot hide the
rest of the calendar.
For submission status use `get_my_upcoming_assignments`.

---

#### `get_calendar_event`
One calendar event in full, including description and address.

**Parameters:**
- `event_id` (required): Numeric calendar event ID

---

#### `list_planner_items`
Use for **"What do I have to do today?"** Complete planner coverage across your
courses: assignment deadlines, instructor-created reading Pages and ungraded
discussions with to-do dates, personal planner notes, and other planner types.
Each item is labelled by kind, with course, schedule, completion/submission
status, ID, and link. A Page to-do is not an assignment-submission deadline.

**Parameters:**
- `start_date` (optional): YYYY-MM-DD or timestamp with an offset; defaults to local midnight today
- `end_date` (optional): Inclusive YYYY-MM-DD or exclusive timestamp with an offset
- `days` (optional): Whole local days from start when end is omitted, default 1, max 366
- `course_identifier` (optional): Course code or Canvas ID
- `timezone` (optional): IANA zone such as America/Los_Angeles; defaults to your Canvas profile time zone
- `incomplete_only` (optional): Exclude completed/submitted/excused work; default false shows all items with status

Fetches every page, handles daylight-saving transitions, includes earlier items
today, and reports errors rather than claiming an empty workload. The narrower
`get_my_todo_items`, `get_my_upcoming_assignments`, and `list_planner_notes` tools
do not replace this daily workload listing.

---

#### `list_planner_notes`
Your own planner notes (the personal to-do items in the Canvas planner).

**Parameters:**
- `start_date` / `end_date` / `days` (optional): Date window, as above
- `course_identifier` (optional): Only notes filed under this course
### Inbox

#### `find_message_recipients`
Find people you can message in a course, with the Canvas user IDs that
`send_message` needs. Returns individual people only, never course, section or
group addresses.

**Parameters:**
- `course_identifier` (required): Course code or Canvas ID
- `search` (optional): Part of a name to match; omit to list everyone you can message. While anonymization is on, a search matches course staff only
- `role` (optional): `any` (default), `staff` (teachers, TAs, designers), `teacher`, `ta`, or `student`
- `limit` (optional): Maximum matches to return, 1-50 (default 25)

**Example:**
```
"What's my CS 101 professor's Canvas user ID?"
"Who are the TAs in this course?"
```

**Returns:** Each match's user ID, display name (fenced as untrusted text, since
people edit their own names), and roles in that course. While
`ENABLE_DATA_ANONYMIZATION` is on (the default), only course staff are named;
everyone else appears under the same `Student_<hash>` pseudonym the server uses
for them elsewhere, so the address book cannot undo anonymization. Because
Canvas matches `search` against real names, a search in that mode returns
course staff only (it never says whether a classmate matched) and asks Canvas
for staff alone, so students are never read or counted; to find a classmate,
list without `search` and pick them out by pseudonym. It reads at most a few
pages of the course address book per call and says when more people may match;
narrow `search` in a large course.

Known limitation: a pseudonym depends only on the user ID, so it is the same in
every course. A person who is staff in one course you share with them (named
here with their user ID) and a student in another is not anonymous in the
second. Your own inbox (`list_conversations`, `get_conversation_details`) also
shows correspondents' real names beside their user IDs.

---

### Student Write Tools

> **Off by default.** These tools only exist if the server operator enabled them
> via `STUDENT_WRITE_TOOLS`, and an instructor can additionally block them in
> their own course. See [Student write configuration](#student-write-configuration).

#### `submit_assignment`
Submit one of your own assignments. **Consumes an attempt.**

This is a deliberate two-call flow. The first call previews and submits nothing;
the second call, carrying the token from the preview, actually submits.

**Parameters:**
- `course_identifier` (required): Course code or Canvas ID
- `assignment_id` (required): Canvas assignment ID
- `submission_type` (required): `online_text_entry`, `online_url`, or `online_upload`
- `body` (for text entry): The content to submit
- `url` (for URL submissions): The URL
- `file_paths` (for uploads, local servers only): Local file paths, any file type
- `file_contents` (for uploads, hosted servers): `[{"name": ..., "content_base64": ...}]`
- `comment` (optional): A comment to include with the submission
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Submit my essay draft to assignment 4821"        → returns a preview
"Yes, submit it"                                   → confirms with the token
```

**Returns:** On the first call, a preview showing the assignment, due and lock
dates, attempts remaining, and exactly what would be sent. On the second, the
submission result including whether Canvas marked it late.

**Files are sent as raw bytes.** Images and PDFs are uploaded as-is, never
converted to text or run through OCR. There is no global list of permitted
extensions: whatever the assignment's own `allowed_extensions` permits is
accepted, so `.heic` photos and `.tex` sources work wherever the instructor
allows them. Limits are 100 MB per file, 100 MB and 20 files per submission.

**Not supported:** group assignments (submitting would bind your whole group) and
quizzes (a separate institutional decision).

---

#### `comment_on_my_submission`
Add a comment to your own submission.

**Parameters:**
- `course_identifier` (required): Course code or Canvas ID
- `assignment_id` (required): Canvas assignment ID
- `comment` (required): The comment text

**Example:**
```
"Add a note to my submission explaining the late turn-in"
```

---

#### `mark_module_item_done`
Mark a module item complete for yourself, for modules using "mark as done"
requirements.

**Parameters:**
- `course_identifier` (required): Course code or Canvas ID
- `module_id` (required): Canvas module ID
- `item_id` (required): Canvas module item ID

---

#### Calendar and planner writes

Each is enabled separately through `STUDENT_WRITE_TOOLS`. They change only the
student's own planner and personal calendar: the personal-calendar tools always
use the caller's own `user_<id>` calendar (read from `/users/self`, never from an
argument), and update/delete read the note or event first and refuse anything
that is not the caller's. A note filed under a course, and a planner item that is
course content, are subject to that course's agent policy. For a calendar event
the course is taken from `effective_context_code` too (section events and
appointment reservations), or from the owning group; an event that cannot be tied
to a course is refused.

| Tool | What it does | Confirmation |
|---|---|---|
| `create_planner_note` | Add a planner note (`title`, `todo_date`, optional `details`, `course_identifier`, linked course item) | none |
| `update_planner_note` | Change a note's title, details, date or course | preview, then token |
| `delete_planner_note` | Delete a note | preview, then token |
| `mark_planner_item_complete` | Tick or untick a planner item (`plannable_type`, `plannable_id`, `course_identifier` for course content, `complete`) | none |
| `create_personal_calendar_event` | Add an event to your personal calendar | none |
| `delete_personal_calendar_event` | Delete an event from your personal calendar (one occurrence of a series) | preview, then token |

`mark_planner_item_complete` reuses an existing planner override when there is
one (including one Canvas stored under the quiz, discussion or page behind an
assignment) and does not submit anything. For course content Canvas also syncs
module progress: ticking satisfies the item's "Mark as done" module requirement and
unticking reverses it, which can re-lock later modules. So course content also
needs `mark_module_item_done` enabled in `STUDENT_WRITE_TOOLS` and allowed by the
course policy. `delete_personal_calendar_event` refuses course
and group events and appointment reservations (deleting a reservation would
cancel a booking with an instructor).
#### `send_message`
Send a new Canvas Inbox message from you to specific people in a course, such as
your instructor or TA. **Two calls:** the first previews and sends nothing; show
the preview to the student, and only after they approve it make the second call
(with the token from the preview), which sends.

**Parameters:**
- `course_identifier` (required): Course code or Canvas ID the message is about
- `recipient_ids` (required): 1-5 numeric Canvas user IDs, from `find_message_recipients`
- `subject` (required): Message subject, at most 255 characters
- `body` (required): Message text, at most 10,000 characters
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Message my CS 101 professor asking whether the midterm regrade is open"  → preview
"Yes, send it"                                                           → sends
```

**Returns:** On the first call, a preview naming every recipient with their role
in the course (and a warning when someone is not course staff), the subject and
the full body. On the second, the ID of the new conversation, which all
recipients share (one thread, so they see each other's replies).

**Limits, on purpose:** at most 5 recipients, each a person Canvas lets you
message in that course. Course-, section- and group-wide addresses
(`course_*`, `section_*`, `group_*`) are refused, and there are no attachments
or bulk sends. Each send starts a new conversation. Text containing this
server's UNTRUSTED CANVAS CONTENT markers is refused.

---

#### `reply_to_conversation`
Reply to an Inbox conversation you are already part of. The reply reaches only
the people already in it; nobody can be added. **Two calls**, like `send_message`.

**Parameters:**
- `conversation_id` (required): Canvas conversation ID, from `list_conversations`
- `body` (required): Reply text, at most 10,000 characters
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Reply to my TA's message: thanks, I'll come to office hours"  → preview
"Send it"                                                       → sends
```

**Returns:** On the first call, a preview of who the reply reaches and the body.
On the second, the new message ID. Previewing never marks the conversation read.

**Limits, on purpose:** refused when the conversation includes more than 5 other
people, so a reply cannot go to a whole class. The course policy of the
conversation's course applies; a conversation tied to no course is refused while
course policies are enabled. The token is void if the conversation's audience
changes before you confirm. The request explicitly addresses the approved
people, so participants added during confirmation do not receive this reply.
Canvas may reject a reply that includes someone without an active enrollment;
reply in Canvas instead. The tool never retries with an unrestricted audience.
Canvas still controls access to the thread and its history; this recipient list
bounds delivery of this message, not later forwarding or thread access.

---

#### Tools that change anything: `ALLOWED_WRITE_TOOLS`

Read tools are always available. Every tool that changes something (a Canvas
write, a message, a local file write, or code execution) exists only if the
operator allows it. A tool that is not allowed is removed at startup, so it is
neither listed nor callable by name.

| Value | Effect |
|---|---|
| unset | No side-effect tools on either transport (read-only). Local stdio servers were unrestricted before this change; set the tools you use |
| set but empty (blank, spaces, only commas) | Same as `none` |
| `none` | No side-effect tools on either transport |
| `all` | Every Canvas-write and local-write tool, but not `execute_typescript` |
| `a,b,c` | Exactly those tools; add `execute_typescript` to allow code execution (it also needs `EXECUTE_TYPESCRIPT_ENABLED`) |

An unknown name, a read tool, or `none` combined with names stops the server at
startup. The allowlist only removes tools; it never registers one that
`CANVAS_ROLE` or `STUDENT_WRITE_TOOLS` left out.

When any tool is withheld, the server's MCP instructions say so, so the
assistant can tell the user that the deployment withholds the tool on purpose
rather than treating it as a missing feature. A read-only server says it is
read-only (on HTTP it also says the user can run Canvas MCP locally to make
changes); a server with a short allowlist names the tools it allows. With the
allowlist unset, a stdio server is read-only too and says so.

Why it exists: an assistant can be steered by instructions planted in
student-written content. Previews and confirmation tokens bind a write to the
request that was previewed, but the assistant receives its own token and can
redeem it, so they do not prove a person approved anything. A tool that does
not exist cannot be misused.

---

#### Student write configuration

Two independent gates, and the second can only ever narrow the first.

**1. Operator ceiling — `STUDENT_WRITE_TOOLS`**

Comma- or space-separated tool names. Empty (the default) means no student write
tool is registered at all.

```bash
STUDENT_WRITE_TOOLS=submit_assignment,comment_on_my_submission
```

Valid names: `submit_assignment`, `comment_on_my_submission`,
`mark_module_item_done`, `create_planner_note`, `update_planner_note`,
`delete_planner_note`, `mark_planner_item_complete`,
`create_personal_calendar_event`, `delete_personal_calendar_event`.
`mark_module_item_done`, `send_message`, `reply_to_conversation`.

**2. Per-course instructor policy**

An instructor states their course's stance in the course syllabus (the default
carrier, because students cannot edit it):

```
agent_writes: deny
```

or, to allow with limits:

```
agent_writes: allow
allow_tools: submit_assignment
note: Allowed for the weekly labs. Ask me before using it on the final project.
```

`COURSE_AGENT_POLICY_DEFAULT` decides what happens in a course that says nothing:
`deny` (the default, instructors opt in) or `allow` (instructors opt out).

The syllabus is the only supported carrier, and that is deliberate. Students can
read it but cannot edit it, so instructor authorship is structural rather than
assumed. A course-page carrier was built and then removed: a page's
`editing_roles` tells you who may edit it *now*, not who wrote it, so a student
who can create pages could author the policy and set it teacher-only in the same
breath. Authorship cannot be established from a student's own token.

Anything ambiguous denies: a malformed policy, contradictory directives (an
`agent_writes: deny` appended under an earlier `allow`), a failed read, or a
course this caller cannot see.

---

### Groups

Read-only tools for the Canvas groups you belong to (project teams, study
groups). Every tool except `list_my_groups` first checks `/users/self/groups`
and refuses a group you are not a member of, even if Canvas would let your
token read it. Group names, descriptions and file names are fenced as untrusted
Canvas content.

A group's discussions and announcements are read with the shared discussion
tools, which take the optional `group_id`: `list_discussion_topics(course_identifier,
group_id=..., include_announcements=True)` lists them, and
`get_discussion_with_replies(course_identifier, topic_id, include_replies=True,
group_id=...)` reads one with its replies (see [Discussions](#discussions)).
`list_my_groups` prints the numeric course ID and group ID those calls need.

#### `list_my_groups`
List your groups with their course, course ID, group category ID and member
count, and how to read a group's discussions with the discussion tools above.
Groups that belong to an account rather than a course have no course ID.

**Parameters:**
- `course_identifier` (optional): Only show your groups in this course (course
  code, `sis_course_id:...` or numeric ID). A course that cannot be found is
  reported as an error, not as "no groups".

**Example:**
```
"Which project team am I on in BADM 350?"
```

#### `get_group_members`
List the members of one of your groups: name and Canvas user ID. Emails, login
IDs and SIS IDs are never shown. Students whose enrollment is inactive are left
out (`exclude_inactive`). With `ENABLE_DATA_ANONYMIZATION` on (the default),
classmates' names appear as stable pseudonyms.

**Parameters:**
- `group_id` (required): Canvas group ID from `list_my_groups`

#### `list_group_files`
List the files stored in one of your groups. A group with files turned off
returns a clear permission message.

**Parameters:**
- `group_id` (required): Canvas group ID
- `search_term` (optional): Part of a file name (2+ characters)
- `sort` (optional): `name`, `size`, `created_at`, `updated_at` (default) or `content_type`
- `order` (optional): `asc` or `desc` (default)

---

### Academic Performance

#### `get_my_course_grades`
View your current grades across all enrolled courses.

**Example:**
```
"What are my current grades?"
"Show me how I'm doing in all my courses"
```

**Returns:** For each course, the current grade from your student enrollment: letter and
percentage, the percentage alone when the course has no letter scheme, or why there is
none (the instructor hides totals from students, nothing is graded yet, or you are not
enrolled as a student).

#### `get_my_assignment_scores`
List your score and status on every assignment in one course, grouped by
assignment group.

**Parameters:**
- `course_identifier` (required): Course code or Canvas ID

**Example:**
```
"Show my scores in CS 161"
"Which assignments am I missing in course 12345?"
```

**Returns:** For each assignment group, its weight (when the course weights
groups) and drop rules; for each assignment, score / points possible, status
(graded, missing, late, excused, unsubmitted, submitted but not graded, pending
review, grade not posted yet, not counted toward the final grade), assignment ID
and due date. Reads `GET /courses/:id` and
`GET /courses/:id/assignment_groups?include[]=assignments&include[]=submission`.

#### `calculate_grade_scenarios`
Recompute your course grade the way Canvas does, try what-if scores, and find
the percentage you need on the remaining work.

**Parameters:**
- `course_identifier` (required): Course code or Canvas ID
- `hypothetical_scores` (optional): What-if points by assignment ID, e.g. `{"12345": 18}`
- `target_percent` (optional): Target course percentage (0-200)
- `target_letter` (optional): Target letter from the scheme in use, e.g. `"A-"` (not with `target_percent`)

**Example:**
```
"What's my grade in Math 2B if I get 18/20 on the next quiz?"
"What do I need on the rest of the assignments to get an A- in CS 161?"
```

**Returns:** The computed current grade (graded work only) and final grade
(ungraded counted as 0), each with a letter and next to Canvas's own
`computed_current_score` / `computed_final_score`, with any disagreement
flagged; a per-group breakdown including which assignments the drop rules
removed; what-if results; the single percentage needed on every remaining
assignment to reach the target (or that it is already secured, needs extra
credit, or is out of reach); which letter scheme was used and where it came
from; and caveats.

**How it calculates:** weighted groups (groups with nothing graded are left out
and the rest rescaled to 100% when their weights total less), or total points
when groups are not weighted; drop lowest/highest and never-drop rules using
Canvas's best-ratio method; excused, `omit_from_final_grade` and ungraded
assignments excluded from the current grade; unposted results (including an
unposted excusal) count as ungraded, as in Canvas's student-visible score.
Scores are rounded as Canvas rounds them before a letter is assigned (and in
points first for a points-based scheme). Letters come from the scheme Canvas
returns with `include[]=grading_scheme` (the course's own, else the
institution default), then the grading standards API, falling back to
Canvas's default scheme when neither is readable. A suspected final grade
override is pointed out. Not reproduced: grading-period weighting, override
scores, unposted scores and assignments Canvas does not show you. When a group
drops both lowest and highest scores the target search is approximate. A result
is a checked solution rather than a proven minimum; a search miss is indeterminate,
because narrow passing intervals between grid points may have been missed.

**Refuses instead of guessing (both tools):** a course that restricts
quantitative data for students (Canvas withholds the numbers); assignment-group
data that is not the documented shape (an entry without a numeric ID,
unreadable drop rules, assignments not listed), which is never trimmed to fit;
and submissions that arrive as a list, which Canvas sends for observer tokens
and which describe other people. `calculate_grade_scenarios` also refuses
`target_letter` when the course's real letter scheme is unknown (Canvas's
default scheme is only a stand-in then); use `target_percent`.

---

### Quizzes (read-only)

These tools never open a quiz, start an attempt, or read questions or answers.
Canvas has two quiz engines: Classic Quizzes have their own API, while New
Quizzes appear to Canvas only as assignments (marked `is_quiz_lti_assignment`),
so their settings and attempt history are not available to students through the
REST API. Both tools say so rather than guess.

#### `list_quizzes`
List the quizzes in one of your courses.

**Parameters:**
- `course_identifier`: Course code or Canvas ID

**Example:**
```
"What quizzes do I have in CS 161?"
"When is my next quiz due?"
```

**Returns:** Classic quizzes by quiz ID (type, due/open/close dates, time limit,
allowed attempts, points, published, lock state) and New Quizzes by assignment ID
(dates, points), each with your submission state. If the instructor has hidden
the Quizzes page (Canvas answers 404), graded Classic quizzes are still listed
from the assignment list.

#### `get_quiz_details`
One quiz's settings and your own attempts.

**Parameters:**
- `course_identifier`: Course code or Canvas ID
- `quiz_id` (optional): Classic quiz ID
- `assignment_id` (optional): Assignment ID of a New Quiz, or of a graded Classic quiz

Pass exactly one of `quiz_id` or `assignment_id`.

**Example:**
```
"How many attempts do I have left on Quiz 3?"
"What was my kept score on the practice quiz?"
```

**Returns:** For a Classic quiz: settings (time limit, allowed attempts, points,
question count, scoring policy, access-code and LockDown Browser requirements),
then your attempts used and remaining, kept score, any attempt in progress, and
the latest finished attempt's score. Earlier attempt history is unavailable:
the plural submissions GET queues grading of overdue attempts even for a
student, so the read-only tool never calls it. Extra attempts your instructor
granted are included. For a New Quiz: the Canvas assignment record and your
gradebook submission, with a note that the rest lives in the New Quizzes
service. If the token has grading rights in the course, attempts are not
requested: Canvas's attempt list would then cover every student and grade their
overdue attempts.

### Peer Review Management

#### `get_my_peer_reviews_todo`
List peer reviews you need to complete.

**Parameters:**
- `course_identifier` (optional): Filter by specific course. Required if `assignment_identifier` is given.
- `assignment_identifier` (optional): Check a specific assignment directly, bypassing the per-course discovery scan. Use this if you know which assignment has your peer review but the general scan doesn't find it.

**Example:**
```
"What peer reviews do I need to complete?"
"Show me my pending peer reviews for ENGL 101"
"Do I have a peer review to do for assignment 4821 in ENGL 101?"
```

**Returns:** Incomplete peer reviews with assignment and course information, each
labeled with its discovery source (`Assignment scan` or `Planner feed`). The
per-course discovery scan (`Assignment scan`) only checks assignments whose
listing carries `peer_reviews: true`; as of #275 it is supplemented with a
Planner API query (`Planner feed`) that mirrors how Canvas's own student
"To Do" list finds pending peer reviews, since the two sources can disagree
on some instances. Results from both are merged and deduplicated.

---

## Educator Tools


### Course Project Group Creation

#### `create_course_groups`

Preview and then explicitly confirm creation of a **new** course group set,
groups, and active-student memberships. Requires explicit `manage_groups_add`,
`manage_groups_manage`, and `read_roster` permissions in the selected course.
The educator profile is a registration filter; Canvas permissions are checked
again on every operation. Both group tools are Canvas writes, absent from HTTP
servers unless the operator enables them through `ALLOWED_WRITE_TOOLS`.

Parameters: `course_identifier` (course code or ID), `group_set_name` (up to 100
characters), `csv_data`, and optional `confirmation_token`.

CSV columns are exactly `group_name,description,canvas_user_id`, in any order.
Use one student per row, repeating the exact group name and description:

```csv
group_name,description,canvas_user_id
Alpha,First synthetic project,101
Alpha,First synthetic project,102
Beta,Second synthetic project,103
```

Names/emails are not matched to people. IDs must identify visible active
students. Duplicate students (even in the same group), conflicting descriptions,
case-ambiguous group names, malformed rows, and existing group-set names are
refused before any write. Limits: 200 students, 50 groups, 250,000 CSV characters;
group names are at most 100 characters and descriptions at most 1,000.
Descriptions are plain text. Names/descriptions carrying untrusted-content fence
markers are refused. Every author-controlled name/description in output is fenced;
roster names, emails, and raw Canvas error bodies are not returned. Client-layer
anonymization remains active, including the new membership reads.

The first call returns the full plan and a token and writes nothing. Show it to
the instructor, obtain explicit approval, then repeat identical arguments with
that single-use token within five minutes. The token binds the caller, course,
plan and freshly re-read state. The tool creates the set, then all groups, then
memberships, reading each result back. A partial report lists created IDs,
confirmed/failed/uncertain/pending members and the last operation's outcome.
There is no rollback or deletion. Check partial output before proceeding.

#### `resume_course_group_creation`

Parameters: the earlier result's `run_id` and optional `confirmation_token`.
No course, group-set, group IDs or changed CSV may be supplied. Only server-held,
caller-owned records of objects created by that run are accepted. A fresh preview
and fresh single-use token are required, with the same permissions and current
ownership and membership revalidated. Still-pending groups may be created inside
the recorded set; existing groups are never adopted by name. Confirmed accepted
memberships are skipped rather than posted again. Changed previously confirmed
memberships are refused rather than silently restored.

Every detected conflict (including accepted memberships, invitations and requests
in another group of the same set) is shown, and **the entire remaining batch is
refused before writing**. Existing assignments are left intact. Resolve the
conflict in Canvas, then request a fresh preview. This tool does not move students
between groups or accept existing pending invitations. New conflicts discovered
during execution stop further writes and are reported together.

If a category/group creation timed out without a trustworthy created ID, automatic
resume stops for manual inspection; retrying could create duplicates. A known
created ID with an unconfirmed read-back is revalidated before resume. An uncertain
membership is reconciled against current membership state before any retry.

Run records are in server memory, caller-bound, limited to 128 records and expire
24 hours after creation. They do not survive restart and require HTTP replica
affinity. Missing/expired records cannot be reconstructed from caller-supplied IDs.
Canvas has no atomic membership compare-and-set: avoid concurrent edits to this
group set during the operation. The server serializes its own group workflows,
rechecks before each dispatch and never intentionally requests reassignment.

Scoped OAuth keys need GET course/permissions/enrollments/group_categories,
GET group_categories/:id and /:id/groups, GET groups/:id and /:id/memberships and
/:id/users/:user_id, plus POST courses/:id/group_categories,
POST group_categories/:id/groups and POST groups/:id/memberships. Course-name
resolution uses the normal course-discovery scopes. No PUT/DELETE scope is used.

---

These tools provide instructors and TAs with course management, grading, analytics, and communication capabilities.

### Assignment Management

#### `list_assignments`
List all assignments for a course.

**Parameters:**
- `course_identifier`: Course code (e.g., "badm_350_120251_246794") or ID
- `raw_dates` (optional, default `false`): append a JSON block with each
  assignment's `due_at`, `unlock_at`, `lock_at`, `updated_at`, `all_dates` and,
  for checkpointed discussions, `has_sub_assignments` and each checkpoint's
  dates, exactly as Canvas returns them (ISO 8601, `null` stays `null`). A
  checkpointed discussion has a null parent `due_at` by design; its dates are on
  the checkpoints. Metadata only: no submission, grade or user fields. Section
  and group titles and checkpoint names are left out.

**Example:**
```
"Show me all assignments in BADM 350"
"List assignments for my Spring 2025 course"
```

---

#### `get_assignment_details`
Get detailed information about a specific assignment.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `raw_dates` (optional, default `false`): append the same JSON dates block as
  `list_assignments` for this assignment (requests `all_dates=true` and
  `include[]=checkpoints` on the same endpoint).

**Example:**
```
"Show me details for Assignment 3"
```

---

#### `get_student_submission`
Read one student's current submitted text and visible text comments.

**Parameters:** `course_identifier` (course code or ID), `assignment_id`, and
`student_id` (numeric Canvas IDs).

**Access and privacy:** Requires an explicit `manage_grades` grant (`true` or the literal string `"true"`)
from Canvas's course permissions endpoint. Canvas authorizes the individual
submission read too. With `ENABLE_DATA_ANONYMIZATION=true` (the default), the
existing client redacts submission bodies and scrubs recognizable PII from
comments. No anonymization bypass or global setting change is performed.
Comments remain free text and may contain indirectly identifying details.

**Output:** HTML is converted to plain text and fenced as untrusted data.
Body processing is limited to 12,000 input characters; at most ten comments
of 800 input characters each are returned, with truncation notices. This
bounds model output and parsing, not Canvas's HTTP response size. Do not grade
from a truncated result without consulting the complete submission in Canvas.
Private, hidden, and draft comments are excluded when marked in the response;
Canvas controls which unmarked comments are visible to the token. Author
metadata, attachments, URLs, media, history, and read-status updates are excluded.
Use `list_submissions(include_body=True)` for bounded bulk text retrieval under
the same permission and anonymization rules.

**Scoped OAuth keys:** Allow GET
`/api/v1/courses/:course_id/permissions` and
`/api/v1/courses/:course_id/assignments/:assignment_id/submissions/:user_id`,
plus the course-discovery scopes used by `course_identifier` resolution.
No write scope is needed by this tool.

---

#### `list_submissions`
View student submissions for an assignment.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `include_body`: Optional boolean, default `False`. Include submitted text
  only after Canvas explicitly grants `manage_grades` in this course.

The default returns compact submission metadata. With `include_body=True`,
HTML is converted to plain text and each body is fenced as untrusted data.
Each body is limited to 12,000 input characters; the complete output, including
metadata and fences, is limited to 60,000 characters. Truncated bodies and the
number of omitted submission records are clearly marked. Read omitted records
with `get_student_submission`; consult Canvas for complete text beyond its body
limit. These limits bound parsing and model output, not the HTTP response size.
Comments, attachments, URLs, media, and submission history are excluded.

The option preserves the existing client anonymization: when
`ENABLE_DATA_ANONYMIZATION=true`, bodies remain redacted. It does not bypass or
change that setting. Scoped OAuth keys also need GET
`/api/v1/courses/:course_id/permissions`, in addition to the submissions-list and
course-discovery scopes. No write scope is needed.

**Example:**
```
"Who has submitted Assignment 2 in BADM 350?"
"Show me submissions for the latest assignment"
```

**Note:** Student data is anonymized if `ENABLE_DATA_ANONYMIZATION=true` in educator's `.env` file.

---

#### `get_assignment_analytics`
Get comprehensive performance analytics for an assignment.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID

**Example:**
```
"Show me analytics for Assignment 3"
"What's the submission rate for the final project?"
```

**Returns:** Submission statistics, grade distribution, completion rates, and performance metrics.

---

#### `create_assignment`
Create a new assignment in a course.

**Parameters:**
- `course_identifier`: Course code or ID
- `name`: Assignment name/title (required)
- `description`: HTML content for the assignment body
- `submission_types`: Comma-separated list of allowed types:
  - `online_text_entry`, `online_url`, `online_upload`
  - `discussion_topic`, `none`, `on_paper`, `external_tool`
- `due_at`: Due date in ISO 8601 format (e.g., "2026-01-26T23:59:00Z")
- `unlock_at`: When assignment becomes available (ISO 8601)
- `lock_at`: When assignment locks (ISO 8601)
- `points_possible`: Maximum points
- `grading_type`: One of `points`, `letter_grade`, `pass_fail`, `percent`, `not_graded`
- `published`: Whether to publish immediately (default: `false` for safety)
- `assignment_group_id`: ID of assignment group to place in
- `peer_reviews`: Enable peer reviews (boolean)
- `automatic_peer_reviews`: Auto-assign peer reviews (boolean)
- `allowed_extensions`: Comma-separated file extensions for uploads (e.g., "pdf,docx,txt")

**Example:**
```
"Create an assignment called 'Week 1 Discussion' worth 10 points, due Jan 26, with online_text_entry submission"
"Add a new essay assignment with PDF and DOCX uploads allowed"
```

**Note:** Assignments are created unpublished by default for safety. Set `published=true` to publish immediately.

---

#### `update_assignment`
Update an existing assignment in a course.

**Parameters:**
- `course_identifier`: Course code or ID (required)
- `assignment_id`: ID of the assignment to update (required)
- `name`: New assignment name/title
- `description`: New HTML content for the assignment body
- `submission_types`: Comma-separated list of allowed types
- `due_at`: New due date in ISO 8601 format
- `unlock_at`: New availability date (ISO 8601)
- `lock_at`: New lock date (ISO 8601)
- `points_possible`: New maximum points
- `grading_type`: One of `points`, `letter_grade`, `pass_fail`, `percent`, `not_graded`
- `published`: Whether the assignment should be published
- `assignment_group_id`: ID of assignment group to move to
- `peer_reviews`: Enable/disable peer reviews
- `automatic_peer_reviews`: Enable/disable auto-assign peer reviews
- `allowed_extensions`: Comma-separated file extensions for uploads
- `expect_updated_at` (optional): The assignment's `updated_at` when you read it. The tool fetches the assignment first and refuses, writing nothing, unless it is the same instant. Compared as timestamps, so `...Z` and `...-05:00` forms of one instant match.
- `find` / `replace` (optional): Edit one fragment of the current description instead of sending `description`. `find` must occur exactly once in the freshly fetched description; on zero or several matches the tool refuses and reports the count. `replace` may be empty to delete the fragment. Supplying `description` as well is an error.
- `require` (optional): List of strings that must already be present in the current description (for example, to confirm an earlier edit is still in place), else the tool refuses.

**Guarded edits (issue 419):** with any of the three guards the tool fetches the assignment, runs the checks, writes once, then reads it back. It reports success only if the read-back proves the write: `updated_at` advanced, the stored body equals the body the write should have produced (for find/replace, the fetched body with the one substitution), compared after whitespace normalization only, so dropped attributes and lost unrelated content both count, and every other field you asked to change reads back with the value sent. It prints the old and new `updated_at`. Anything it cannot establish, including HTML that Canvas rewrote, is reported as unconfirmed, never as success. With none of them the call behaves exactly as before.

**Example:**
```
"Change the due date for Assignment 3 to Feb 15 at midnight"
"Update Quiz 1 to be worth 50 points instead of 25"
"Publish Assignment 4"
```

**Note:** Only fields you specify will be updated. Omitted fields remain unchanged.

---

#### `delete_assignment_with_confirmation`
Delete an assignment. **Permanent, and it takes every submission and grade with it.** Two-step: preview first, then confirm with the token.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID to delete
- `require_name_match` (optional): Only delete if the assignment name matches this string exactly
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Delete the duplicate 'Homework 1' assignment, but show me first"
```

**Returns:** Preview with name, due date, points and whether submissions exist (no token), then the deletion result.

---

### Content Migration

#### `create_content_migration`
Preview and confirm a request to copy the full contents of one course into another.

**Signature:**
```python
create_content_migration(
    target_course_identifier: str | int,
    source_course_identifier: str | int,
    old_start_date: str | None = None,
    old_end_date: str | None = None,
    new_start_date: str | None = None,
    new_end_date: str | None = None,
    confirmation_token: str | None = None,
) -> dict[str, Any]
```

The first call never starts a migration. It resolves both courses, rejects a
source and target that resolve to the same Canvas course, validates the optional
date shift, and returns a preview with counts of the target's current
assignments, pages, modules, discussions, and files where those lists are
readable. These counts describe occupancy only; they are not a content-level
diff of likely collisions. A non-empty target receives an explicit duplicate-risk
warning.

Date shifting accepts either none or all four date fields. Both the old and new
start dates must be earlier than their matching end dates. This tool does not
expose `dry_run` or selective imports.

**Preview and confirmation example:**
```python
preview = create_content_migration(
    target_course_identifier="BADM_350_FALL_2026",
    source_course_identifier="BADM_350_FALL_2025",
    old_start_date="2025-08-25",
    old_end_date="2025-12-19",
    new_start_date="2026-08-24",
    new_end_date="2026-12-18",
)

# Show the complete preview to the educator and obtain explicit confirmation.
started = create_content_migration(
    target_course_identifier="BADM_350_FALL_2026",
    source_course_identifier="BADM_350_FALL_2025",
    old_start_date="2025-08-25",
    old_end_date="2025-12-19",
    new_start_date="2026-08-24",
    new_end_date="2026-12-18",
    confirmation_token=preview["confirmation_token"],
)
```

The token is short-lived, single-use, and bound to the canonical source and
target plus the exact normalized date options. Changed arguments invalidate and
burn it. A returned migration ID confirms only that Canvas created the migration
record; it does not mean the migration completed or that content was copied.
If the POST fails ambiguously or the response has no migration ID, the result
sets `migration_start_unconfirmed=true`. Check the target course's migration
history before retrying, because a timeout can occur after the request reached
Canvas.

---

#### `get_content_migration_status`
Read one migration and one progress snapshot.

**Signature:**
```python
get_content_migration_status(
    course_identifier: str | int,
    migration_id: str | int,
) -> dict[str, Any]
```

Each invocation performs exactly one progress read. It does not sleep, loop, or
run a background job. For `queued` or `running`, the result sets
`terminal=false`, `poll_again=true`, and provides concrete arguments for the
next call. Repeat only when the caller is ready to poll again:

```python
status = get_content_migration_status(
    course_identifier=started["next_action"]["arguments"]["course_identifier"],
    migration_id=started["migration_id"],
)

if status.get("poll_again"):
    status = get_content_migration_status(**status["next_action"]["arguments"])
```

When progress is terminal, the tool reads all paginated migration issues:

- `completed` with no issues is a clean completion.
- `completed_with_issues` includes every returned issue, sets
  `requires_review=true`, and uses a warning rather than an error.
- `failed` is terminal and returns a top-level error plus any readable issues.
- If issues cannot be read, `issues_checked=false` is returned with the progress
  snapshot; the tool never substitutes an empty issue list.
- A missing or unknown progress state is an error and is never treated as
  completion.

Canvas-authored progress messages and issue descriptions or administrator error
details are provenance-fenced as untrusted data in the tool output.

---

### Grading & Rubrics

#### `create_rubric`
Create a new rubric in a course, optionally attaching it to an assignment that has no rubric.
The tool checks the assignment before writing and refuses creation if it finds
rubric metadata or cannot verify the assignment. Use `update_rubric` to edit
the attached rubric.

Uses bracket-notation form-data encoding required by the Canvas rubric API.

**Parameters:**
- `course_identifier`: Course code or ID
- `title`: Rubric title
- `criteria`: JSON string defining criteria (see example below)
- `assignment_id` (optional): Numeric ID of an assignment that has no rubric
- `use_for_grading` (optional): Use rubric for grade calculation when associating (default: false)
- `reusable` (optional): Make rubric reusable across courses (default: false)
- `free_form_criterion_comments` (optional): Allow free-form comments per criterion (default: false)

**Criteria JSON format:**
```json
{
  "c1": {
    "description": "Content Quality",
    "points": 10,
    "ratings": [
      {"description": "Excellent", "points": 10},
      {"description": "Satisfactory", "points": 7},
      {"description": "Needs Work", "points": 3}
    ]
  },
  "c2": {
    "description": "Grammar",
    "points": 5,
    "ratings": [
      {"description": "No errors", "points": 5},
      {"description": "Minor errors", "points": 3}
    ]
  }
}
```

**Example:**
```
"Create a rubric called 'Essay Rubric' in CS101 with two criteria: Content (10 pts) and Grammar (5 pts)"
"Create a rubric and associate it with Assignment 456 for grading"
```

---

#### `update_rubric`
Safely edit the title, descriptions, and points of an existing rubric without
silently re-keying criteria or ratings.

Canvas treats rubric updates as full replacement rather than PATCH. This tool
therefore requires the complete existing structure and allows no criterion or
rating additions/removals. Call it once to receive a no-write preview and
single-use token, show the preview to the educator, then call it again with the
same arguments and `confirmation_token`.

**Parameters:**
- `course_identifier`: Course code or ID
- `rubric_id`: Existing rubric ID
- `rubric_association_id`: Existing rubric-association **join-record** ID
- `title`: Complete replacement title
- `criteria`: Complete JSON object keyed by existing criterion IDs. Each
  criterion and rating must repeat its ID inside the object.
- `free_form_criterion_comments` (optional): Whether free-form criterion
  comments are enabled; omit it to preserve the current setting
- `confirmation_token` (optional): Token returned by the preview call

**Criteria JSON format:**
```json
{
  "_c1": {
    "id": "_c1",
    "description": "Evidence",
    "points": 10,
    "ratings": {
      "_r1": {"id": "_r1", "description": "Strong", "points": 10},
      "_r2": {"id": "_r2", "description": "Developing", "points": 5}
    }
  }
}
```

The preview is invalidated if the rubric or association changes before
confirmation. After the PUT, the tool verifies that Canvas returned the same
rubric and association IDs, then reads the rubric back and compares the full
requested state. If Canvas created a copy or normalized content unexpectedly,
the result is **unconfirmed**; check Canvas before retrying. The tool never
retries a rubric update automatically.

Use the Canvas UI for structural additions or removals.

---

#### `create_rubric_from_csv`
Create one or more rubrics in a course from a CSV string using Canvas's native rubric CSV import endpoint. Uploads the CSV, then polls the import job until it reaches a terminal state.

**Parameters:**
- `course_identifier`: Course code or ID
- `csv_content`: The CSV content as a string. **A `Rubric Name` column is required** — Canvas rejects the import without it.

**Required CSV format:**

```csv
Rubric Name,Criteria Name,Criteria Description,Criteria Enable Range,Rating Name,Rating Description,Rating Points,Rating Name,Rating Description,Rating Points
Essay Rubric,Clarity,Is the argument clear,false,Excellent,Very clear,10,Poor,Unclear,2
```

Repeat the `Rating Name,Rating Description,Rating Points` triple for each rating level. Use a distinct `Rubric Name` per row to create multiple rubrics in one import.

**Two behaviours worth knowing:**

- **Imported rubrics land in Canvas's `Draft` state and are NOT returned by `list_rubrics`.** They *are* visible in the course's Rubrics page. Do not treat an empty `list_rubrics` result as evidence the import failed.
- Canvas returns `succeeded_with_errors` when the file parses but some rows are rejected. That is a terminal state, not a transient one, and it can mean **zero** rubrics were created — check the reported error messages rather than assuming partial success.

**Example:**
```
"Create a rubric in CS101 from this CSV: Rubric Name,Criteria Name,Criteria Description,Criteria Enable Range,Rating Name,Rating Description,Rating Points / Essay Rubric,Clarity,Is it clear,false,Excellent,Very clear,10"
```

**Note:** CSV-imported rubrics appear in Canvas as **Draft** items. They may not appear immediately in `list_rubrics`; verify imports in the course Rubrics UI.

---

#### `list_rubrics`
List all rubrics in a course.

**Parameters:**
- `course_identifier`: Course code or ID

**Example:**
```
"Show me all rubrics in CS101"
```

---

#### `get_rubric`
View rubric criteria and point values, with every criterion and rating
description complete. Accepts either a rubric ID or an assignment ID.
(`list_rubrics` shortens long descriptions and points here when it does.)

**Parameters:**
- `course_identifier`: Course code or ID
- `rubric_id` (optional): Rubric ID
- `assignment_id` (optional): Assignment ID (fetches the rubric attached to this assignment)

**Example:**
```
"Show me the rubric for Assignment 4"
"What rubric criteria are in rubric 789?"
```

---

#### `get_rubric_assessment`
View the rubric assessment submitted for a student's submission.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `student_id`: Student user ID

---

#### `associate_rubric`
Link a rubric to an assignment.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `rubric_id`: Rubric ID
- `use_for_grading`: Boolean (true/false)

---

#### `grade_with_rubric`
Grade a student submission using a rubric.

Before submitting, the tool reads the assignment's rubric and grading settings.
It submits nothing if those settings cannot be read or
`use_rubric_for_grading` is not explicitly true. Attach the rubric with
`associate_rubric(..., use_for_grading=true)` or configure it in Canvas first.
After submission, success requires a returned grade and a score matching the
expected total for a complete rubric assessment, excluding criteria marked
`ignore_for_scoring`.
An unconfirmed result may already have saved an
assessment; check Canvas before retrying.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `user_id`: Student ID
- `rubric_assessment`: JSON with criterion ratings
- `comment` (optional): Student-visible feedback; omit unless explicitly requested
- `replace_existing` (optional): Replace a grade the student already has (default: false). See below.

The tool reads the student's current grade before submitting. If the student
already has a score or is excused, it submits nothing and says what is there,
unless `replace_existing` is true. One kind of score is replaced without
asking, and the result says so: a score Canvas entered itself, with no grader,
once the student has submitted after it (for example the missing-submission
policy's zero, before late work arrived). A grade a person entered always needs
`replace_existing`.

---

#### `bulk_grade_submissions`
Grade multiple submissions concurrently.

**Context use:** Process bulk operations locally without loading every item into the model's context. Actual savings depend on the workload and selected output.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `grades`: Dictionary mapping user IDs to grade information
  ```json
  {
    "user_id": {
      "rubric_assessment": {...},  // Optional: rubric-based grading
      "grade": <number>,            // Optional: simple grade
      "comment": "<string>"         // Optional: feedback comment
    }
  }
  ```
- `dry_run` (optional): If true, analyze but don't submit grades (default: false)
- `max_concurrent` (optional): Maximum concurrent grading operations (default: 5)
- `rate_limit_delay` (optional): Delay between batches in seconds (default: 1.0)
- `replace_existing` (optional): Replace grades students already have (default: false)

Before any grade is sent, including in a dry run, the tool reads every listed
student's current grade. If any of them already has a score or is excused, it
submits nothing and lists them, unless `replace_existing` is true. A score
Canvas entered itself, with no grader, is replaced without asking once the
student has submitted after it (for example the missing-submission policy's
zero, before late work arrived), and the line says what it replaced. A grade a
person entered always needs `replace_existing`. Large classes are read 100
students at a time, the most Canvas accepts per request.

**Example Usage - Rubric Grading:**
```
"Grade these 3 students using the rubric:
- User 9824: 100 points for criterion _8027 with comment 'Excellent work!'
- User 9825: 75 points for criterion _8027 with comment 'Good work'
- User 9826: 50 points for criterion _8027 with comment 'Needs improvement'"
```

**Example Usage - Simple Grading (no comments):**
```
"Grade these submissions with simple points:
- User 9824: 100 points
- User 9825: 85 points"
```

> **Comments are opt-in.** `comment` is student-visible in SpeedGrader, it
> **appends** on every call rather than replacing, and it cannot be un-sent.
> Ask for one only when you want written feedback — "assign grade 8" means the
> grade alone. A comment that only restates the grade or notes that grading
> happened is worse than none.

**Returns:** Summary of grading operation including total submissions, successfully graded, failed attempts, and any error details.

**Notes:**
- Supports both rubric-based grading and simple point-based grading
- `dry_run: true` previews the grade **and** any comment that would be posted
- Can mix and match grading styles for different students
- Automatically validates rubric configuration before grading
- For any rubric-based grade, it first reads the rubric and grading settings;
  an unreadable assignment or `use_rubric_for_grading` other than true stops
  the entire batch before any grade is submitted
- A rubric grade counts as successful only when Canvas returns a grade and
  a score matching the expected total for a complete rubric assessment, excluding
  criteria marked `ignore_for_scoring`; unconfirmed entries are reported as failed even
  though an assessment may have been saved, so check Canvas before retrying
- Use `dry_run=true` to preview grades before applying
- For custom bulk grading logic that can return selected output, consider `execute_typescript` with `bulkGrade` from the code execution API

---

### Student Analytics

#### `get_student_analytics`
Per-student engagement analytics for every student in a course, from Canvas's
`/analytics/student_summaries` endpoint. It returns one ranked table for the
whole course; there is no single-student filter.

**Parameters:**
- `course_identifier`: Course code or ID
- `include_participation` (optional): Include participation counts (default `true`)
- `include_assignment_stats` (optional): Include on-time/late/missing counts (default `true`)
- `include_access_stats` (optional): Include page view counts (default `true`)
- `sort_by` (optional): `engagement_score` (default, ascending, so the least engaged come first), `page_views`, `participations`, or `name`

**Example:**
```
"Show me student engagement in BADM 350"
"Which students are least engaged in my course?"
```

**Returns:** A table of every student with an engagement score (0-100), page views, participations, and on-time/late/missing/total assignment counts.

---

#### `check_enrollment`
Check whether a specific campus login ID is enrolled in a course. Answers a roster-membership question about an externally-supplied person (not the caller) and returns **only** a yes/no plus minimal enrollment metadata — never the roster, names, or grades. Requires a Canvas token with roster-admin rights.

> **A token without roster rights does not fail loudly.** Canvas returns HTTP 200 with the full roster and silently omits `login_id`/`sis_user_id` from every user, so the identifier can never match. This tool detects that and answers **INDETERMINATE**, never "no" — permission-blindness is not absence. To ask about *yourself*, use [`get_my_enrollments`](#get_my_enrollments) instead, which needs no roster permission.

**Parameters:**
- `course_identifier`: Course code, name, numeric ID, or SIS ID (an SIS ID outside your course list needs the `sis_course_id:` prefix)
- `net_id`: The person's campus login ID — a NetID (UIUC), uniqname (UMich), campus ID, or the full email-style Canvas login. Matched case-insensitively against `login_id`, then `sis_user_id`. **Not** a display name.
- `role` (optional): Enrollment type that satisfies the check — `student` (default), `teacher`, `ta`, `observer`, `designer`, or `any`
- `active_only` (optional): Only count active enrollments (default `true`)

**Example:**
```
"Is netid jdoe2 enrolled in BADM 350?"
```

**Returns:** A yes/no answer with the enrollment state, role, and which field matched. Data-minimizing by design — built for external access gating (e.g. UniQuick) without exposing the class roster.

> **Identifier form is flexible, but never guessed at.** Canvas does not define what `login_id` holds — UIUC stores the bare NetID (`jdoe2`), other instances store the full email (`jdoe2@umich.edu`). An exact match always wins. Failing that, a **bare** identifier may match a domain-qualified roster value (`zqian` finds `zqian@umich.edu`), because there the roster's own domain is authoritative. The reverse is not inferred: since this tool is used as an access gate, anything unverifiable returns **AMBIGUOUS** rather than a yes or a no —
>
> - two differing full addresses (`jdoe@school.edu` vs `jdoe@other.edu`) are different people, and a bare `sis_user_id` on that same user will not override their own domain;
> - an identifier matching several people by local part alone is not resolved by roster order;
> - a qualified identifier offered to a roster of bare IDs is unverifiable — `jdoe@attacker.example` has as much claim on a stored `jdoe` as the real domain does. Re-run with the bare ID.

> **`role` defaults to `student`, and a NO is scoped to that role.** Asking about a teacher with the default answers `NO — … has no active 'student' enrollment`, which is true but reads as "not in this course". The answer now names any other role the person holds (`They ARE enrolled in this course, as: TeacherEnrollment`). Pass `role="any"` when you only want to know whether they are in the course at all.

---

### Peer Review Management

#### `list_peer_reviews`
List all peer review assignments.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID

**Returns:** Reviews grouped by reviewee, each naming its reviewer (`assessor_id`) and status. Every page of each submission's reviews is read. If any submission's reviews cannot be read, a warning listing those students appears before the list, so a partial list is never presented as complete.

**Example:**
```
"Show me peer review assignments for Assignment 2"
```

---

#### `get_peer_review_completion_analytics`
Analyze peer review completion rates.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID

**Example:**
```
"How many students completed peer reviews for Assignment 2?"
"Show me peer review completion statistics"
```

**Returns:** Completion rates, incomplete reviews, and student-level breakdown.

---

#### `get_peer_review_comments`
Extract actual peer review comment text and metadata.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID

**Example:**
```
"Show me peer review comments for Assignment 3"
```

---

#### `analyze_peer_review_quality`
Comprehensive quality analysis of peer review comments.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID

**Example:**
```
"Analyze the quality of peer reviews for Assignment 2"
```

**Returns:** Quality metrics including length, specificity, constructiveness, and patterns.

---

#### `identify_problematic_peer_reviews`
Flag low-quality peer reviews needing attention.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID

**Example:**
```
"Which peer reviews need improvement?"
```

---

#### `assign_peer_review`
Manually assign a peer review.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `reviewer_id`: Student who will review
- `reviewee_id`: Numeric Canvas user ID of the student being reviewed

Looks up the reviewee's submission directly. If Canvas has no submission record
for that student on the assignment (for example, they are not assigned to it),
the tool returns an error and assigns nothing. It never creates a submission on
the student's behalf.

---

#### `get_peer_review_assignments`
Get the peer review mapping showing who reviews whom, with completion status.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `include_names` (optional): Include student names (default: true)
- `include_submission_details` (optional): Include submission metadata (default: false)

**Example:**
```
"Who is reviewing whom on the essay assignment?"
```

**Returns:** Reviewer-to-reviewee mapping with per-review completion status.

---

#### `generate_peer_review_report`
Generate a peer review completion report with summary statistics, analytics, and follow-up recommendations.

> **Local file exports require a local (stdio) server.** Over HTTP, `save_to_file=true` is refused; use `save_to_file=false` to receive the report instead.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `report_format` (optional): `markdown` (default), `csv`, or `json`
- `include_executive_summary` (optional): Include executive summary (default: true)
- `include_student_details` (optional): Include student details (default: true)
- `include_action_items` (optional): Include action items (default: true)
- `include_timeline_analysis` (optional): Include timeline analysis (default: true)
- `save_to_file` (optional): Save report to a local file (default: false)
- `filename` (optional): Custom filename for the saved report

**Example:**
```
"Generate a peer review completion report for assignment 4821"
```

---

#### `get_peer_review_followup_list`
Get a prioritized list of students needing follow-up on peer review completion.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `priority_filter` (optional): `urgent`, `medium`, `low`, or `all` (default: all)
- `include_contact_info` (optional): Include email addresses (default: false)
- `days_threshold` (optional): Days since assignment for urgency calculation (default: 3)

**Example:**
```
"Which students still owe peer reviews?"
```

**Returns:** Prioritized list of students to follow up with, by incomplete review count.

---

#### `send_peer_review_followup_campaign`
Complete workflow: analyze peer review completion and send targeted reminders.

**Two-step by design.** Call it without a `confirmation_token` to get the
analytics plus the fully rendered subject/body of each reminder batch (urgent
vs gentle) and a single-use token; call again with the token to send. The
token commits to the recipients AND the rendered text, so it is void if the
completion analytics shifted or the assignment was renamed in between.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Analyze peer review completion and remind everyone who's behind"
```

**Returns:** Without a token: analytics, planned reminder groups, and a
`confirmation_token` (nothing sent). With a valid token: campaign summary with
send results.

---

#### `generate_peer_review_feedback_report`
Create instructor-ready reports on peer review quality.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `report_type` (optional): `comprehensive` (default), `summary`, or `individual`
- `include_student_names` (optional): Include student names (default: false)
- `format_type` (optional): `markdown` (default), `html`, or `text`

**Example:**
```
"Generate a peer review quality report for the essay assignment"
```

---

#### `extract_peer_review_dataset`
Export all peer review data for external analysis.

> **Local file exports require a local (stdio) server.** Over HTTP, the default `save_locally=true` is refused; explicitly set `save_locally=false` to receive the dataset instead.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `output_format` (optional): `csv` (default), `json`, or `xlsx`
- `include_analytics` (optional): Include quality analytics (default: true)
- `anonymize_data` (optional): Anonymize student data (default: true)
- `save_locally` (optional): Save file locally (default: true)
- `filename` (optional): Custom filename

**Example:**
```
"Export all peer review data for the essay assignment as CSV"
```

---

### Communication & Messaging

#### `send_conversation`
Send messages to students.

**Every send is two-step, including to a single recipient:** call without a
`confirmation_token` to get a preview (recipients, subject, body, attachments,
delivery flags) plus a single-use token. Show the preview to the educator and,
only after they approve it, call again with the token and identical arguments to
send. The token binds the message to the preview; it does
not show that a person approved it, so the client's own tool-approval prompt is
what puts a human in the loop. On a hosted (HTTP) server this tool exists only if
the operator lists it in `ALLOWED_WRITE_TOOLS`.

A single `course_*`, `section_*` or `group_*` recipient address can reach many
people. The preview shows that address, not the people behind it, so make sure
the educator knows who it covers before they approve.

**Separate or shared messages.** With several recipients,
`group_conversation=true` on its own puts everyone in one shared conversation,
where they can see who else received it. For anything private, such as a reminder
about missing work, keep the messages separate: leave `group_conversation` off,
or, to set your own subject, use `group_conversation=true` together with
`bulk_message=true`.

**Parameters:**
- `course_identifier`: Course code or ID
- `recipient_ids`: Canvas user IDs (array)
- `subject`: Message subject (max 255 characters)
- `body`: Message content
- `group_conversation` (optional): Needed for a custom subject (default `false`). On its own it creates one shared conversation; add `bulk_message=true` to keep messages separate
- `bulk_message` (optional): With `group_conversation=true`, send each recipient a separate message with the same subject (default `false`)
- `context_code` (optional): Course context, e.g. `course_60366` (defaults to the resolved course)
- `mode` (optional): `sync` (default) or `async` (use `async` for more than 100 recipients)
- `force_new` (optional): Force a new conversation even if one exists (default `false`)
- `attachment_ids` (optional): Attachment IDs (array)
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Send a separate message to each student who hasn't submitted Assignment 3"
```

---

#### `send_peer_review_inbox_messages`
Send direct Canvas Inbox messages about incomplete peer reviews. This tool sends
ordinary conversation messages; it does **not** invoke Canvas's native
peer-review reminder action. It verifies the course-level `manage_grades`
permission before preparing or sending a message.

**Two-step by design.** Call it without a `confirmation_token` to get a preview
(recipients, composed subject and body) plus a single-use token. Show the
preview to the educator and, only after they approve it, call again with the
token and identical arguments to send. The token is void if the
composed message changed (e.g. the assignment was renamed). As with
`send_conversation`, a `course_*`, `section_*` or `group_*` address in
`recipient_ids` can reach many people, and the preview shows only the address.

**Parameters:**
- `course_identifier`: Course code or ID
- `assignment_id`: Assignment ID
- `recipient_ids`: Students to message (array)
- `custom_message` (optional): Custom message template
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Send reminders to students who haven't completed peer reviews"
```

---

#### `send_bulk_messages_from_list`
Send customized messages to multiple recipients using templates with per-recipient variables.

**Two-step by design.** Call it without a `confirmation_token` to get a preview
that renders **every** outbound message plus a single-use token; show the
preview to the educator and, only after they approve it, call again with the
token and identical arguments to actually send. Rows with invalid or alias user IDs, or that fail to render,
fail the preview before a token is issued. The token expires after a few
minutes and is void if any argument changed since the preview. This prevents
content read from Canvas (e.g. a student-authored message) from silently
triggering a bulk send.

**Parameters:**
- `course_identifier`: Course code or ID
- `recipient_data`: List of dicts with recipient info and template variables
- `subject_template`: Subject with placeholders (e.g., `"Reminder - {missing_count} reviews"`)
- `body_template`: Body with placeholders (e.g., `"Hi {name}, you have {missing_count}..."`)
- `context_code` (optional): Course context
- `mode` (optional): `sync` (default) or `async`
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Send this templated reminder to these 12 students"
```

**Returns:** Without a token: a preview with `confirmation_token` (nothing sent).
With a valid token: per-recipient success/failure summary of sent messages.

---

#### `create_announcement`
Post course announcements. Before posting, the tool checks the course's
announcement permission and refuses on an explicit denial. Canvas can
occasionally accept the request but create a regular discussion instead; the
tool verifies the returned type, deletes that unintended topic automatically,
and reports failure. If cleanup cannot be confirmed, the response includes the
topic ID when Canvas returned one and tells the user to check the course and
remove the unintended topic. It never falls back to a discussion post.

**Parameters:**
- `course_identifier`: Course code or ID
- `title`: Announcement title
- `message`: Announcement content
- `delayed_post_at` (optional): ISO 8601 datetime to schedule posting; without it the announcement posts immediately
- `lock_at` (optional): ISO 8601 datetime to auto-lock the announcement

**Example:**
```
"Create an announcement about tomorrow's exam"
```

---

### Discussion Management

#### `create_discussion_topic`
Start a new discussion forum.

**Parameters:**
- `course_identifier`: Course code or ID
- `title`: Discussion title
- `message`: Initial post content

---

#### `update_discussion_topic`
Edit an existing discussion topic or announcement (title, body, publish state, etc.).

Every update first reads the topic through REST. Anonymous topics are refused
without sending an update; open them in the Canvas UI to edit them. If REST
returns 404 but the topic is still listed, the tool explains that it exists
and REST does not serve it. The optional GraphQL fallback is read-only.

**Parameters:**
- `course_identifier`: Course code or ID
- `topic_id`: Discussion topic ID
- `title`: New title (optional)
- `message`: New body content, HTML supported (optional)
- `published`: Publish or unpublish (optional)
- `pinned`: Pin or unpin (optional)
- `locked`: Lock or unlock (optional)
- `delayed_post_at`: Schedule posting, ISO 8601 (optional)
- `lock_at`: Auto-lock datetime, ISO 8601 (optional)
- `require_initial_post`: Require initial post before viewing replies (optional)
- `expect_body_sha256` (optional): SHA-256 (hex) of the message exactly as Canvas returned it when you read it. Canvas gives discussion topics **no `updated_at`** (a topic GET's only timestamps are `created_at`, `delayed_post_at`, `last_reply_at`, `lock_at` and `posted_at`), so the body hash is the drift check: the tool refuses, writing nothing, if the current message hashes differently. Every guarded edit prints the new hash for the next edit.
- `expect_updated_at`: not supported on topics; passing it is an error that points to `expect_body_sha256`.
- `find` / `replace` (optional): Edit one fragment of the current message instead of sending `message`. `find` must occur exactly once in the freshly fetched message; on zero or several matches the tool refuses and reports the count. `replace` may be empty to delete the fragment. Supplying `message` as well is an error.
- `require` (optional): List of strings that must already be present in the current message (for example, to confirm an earlier edit is still in place), else the tool refuses.

**Guarded edits (issue 419):** with any of the guards the tool uses the preflight topic read, runs the checks, writes once, then reads it back. It reports success only if the read-back proves the write: the stored message equals the message the write should have produced (for find/replace, the fetched message with the one substitution), compared after whitespace normalization only, so dropped attributes and lost unrelated content both count, and every other field you asked to change reads back with the value sent. It prints the old and new body SHA-256. Anything it cannot establish, including HTML that Canvas rewrote, is reported as unconfirmed, never as success. Without guards, ordinary topic updates still use the preflight read but do not add read-back verification.

**Example:**
```
"Update the Week 1 discussion prompt to mention Claude and Gemini"
```

---

#### `reply_to_discussion_entry`
Respond to student discussion posts.

**Parameters:**
- `course_identifier`: Course code or ID
- `topic_id`: Discussion topic ID
- `entry_id`: Specific post ID
- `message`: Your response

**Example:**
```
"Reply to John's post in the Week 5 discussion"
```

---

### Announcement Management

Deletion is **permanent** — Canvas may retain a recycle-bin copy depending on admin settings, but do not count on it.

**Every delete tool is two-step.** Call it without `confirmation_token` and it returns a preview of exactly what would be deleted plus a single-use token; nothing is deleted. Call it again with the token and identical arguments to delete. The token expires in 5 minutes and stops matching if the target changed in between (retitled, different match set), so the preview the user saw is the deletion they get.

#### `delete_announcement_with_confirmation`
Delete a single announcement.

**Parameters:**
- `course_identifier`: Course code or ID
- `announcement_id`: Announcement ID to delete
- `require_title_match` (optional): Only delete if the title matches this string exactly
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Delete the 'Old Exam Info' announcement, but show me it first"
```

---

#### `bulk_delete_announcements`
Delete multiple announcements by ID.

**Parameters:**
- `course_identifier`: Course code or ID
- `announcement_ids`: List of announcement IDs to delete
- `stop_on_error` (optional): Stop at the first failed deletion; if false, continue with the rest (default: false). Delete phase only; the preview resolves every ID regardless
- `limit` (optional): Max announcements per call (default: 25); pass a higher value to override
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Delete announcements 101, 102, and 103 from BADM 350"
```

**Returns:** Preview with titles and any unreachable IDs (no token), then a per-announcement success/failure summary.

---

#### `delete_announcements_by_criteria`
Delete announcements matching criteria such as age or title patterns.

**Parameters:**
- `course_identifier`: Course code or ID
- `criteria`: Dict with keys: `title_contains`, `older_than` (ISO), `newer_than` (ISO), `title_regex`
- `limit` (optional): Max announcements to delete (safety limit)
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Delete all announcements older than 90 days (preview first)"
```

**Returns:** The matched list with a token; the token is bound to that exact match set, so if the listing drifts before you confirm, the call refuses instead of deleting something you never saw.

---

### Page Management

For reading pages, see [Content Access](#content-access); for publish/unpublish and other settings, see [Page Settings](#page-settings).

#### `create_page`
Create a new page in a course.

**Parameters:**
- `course_identifier`: Course code or ID
- `title`: Page title
- `body`: HTML content for the page
- `published` (optional): Whether to publish (default: true)
- `front_page` (optional): Whether to set as front page (default: false)
- `editing_roles` (optional): Who can edit (default: "teachers")

**Example:**
```
"Create a course page called 'Office Hours' with this content"
```

**Returns:** Created page details including URL slug and publication state.

---

#### `edit_page_content`
Replace the content of an existing page.

**Parameters:**
- `course_identifier`: Course code or ID
- `page_url_or_id`: Page URL slug or page ID
- `new_content`: New HTML body for the page; replaces the whole body. Required unless `find`/`replace` is used.
- `title` (optional): New title for the page
- `expect_updated_at` (optional): The page's `updated_at` when you read it. The tool fetches the page first and refuses, writing nothing, unless it is the same instant. Compared as timestamps, so `...Z` and `...-05:00` forms of one instant match.
- `find` / `replace` (optional): Edit one fragment of the current body instead of sending `new_content`. `find` must occur exactly once in the freshly fetched body; on zero or several matches the tool refuses and reports the count. `replace` may be empty to delete the fragment. Supplying `new_content` as well is an error.
- `require` (optional): List of strings that must already be present in the current body (for example, to confirm an earlier edit is still in place), else the tool refuses.

**Guarded edits (issue 419):** with any of the three guards the tool fetches the page, runs the checks, writes once, then reads it back. It reports success only if the read-back proves the write: `updated_at` advanced, the stored body equals the body the write should have produced (for find/replace, the fetched body with the one substitution), compared after whitespace normalization only, so dropped attributes and lost unrelated content both count, and every other field you asked to change reads back with the value sent. It prints the old and new `updated_at`. Anything it cannot establish, including HTML that Canvas rewrote, is reported as unconfirmed, never as success. With none of them the call behaves exactly as before.

**Example:**
```
"Update the 'Course Policies' page with this new HTML"
```

---

#### `delete_page`
Delete a page from a course. **Permanent.** Two-step: preview first, then confirm with the token.

**Parameters:**
- `course_identifier`: Course code or ID
- `page_url_or_id`: Page URL slug or page ID to delete
- `require_title_match` (optional): Safety check — only delete if the page title matches exactly
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Example:**
```
"Delete the outdated 'Fall 2024 Schedule' page"
```

---

### File Management

For listing, downloading, and reading course files (available to both roles), see [Files](#files) under Shared Tools.

#### `upload_course_file`
Upload a local file to Canvas course storage.

> **Local (stdio) servers only.** `file_path` is read from the *server's*
> filesystem. On a shared HTTP server that is somebody else's host, so the tool
> refuses the request rather than let a remote caller name any file the service
> account can read.

**Parameters:**
- `course_identifier`: Course code or ID
- `file_path`: Absolute path to the local file to upload (stdio only)
- `folder_path` (optional): Canvas folder path (default: "course files" root)
- `display_name` (optional): Override the filename shown in Canvas
- `on_duplicate` (optional): `rename` (default) or `overwrite`

**Example:**
```
"Upload lecture5.pdf to the course files"
```

**Returns:** Uploaded file details including the Canvas file ID, usable with `add_module_item` (`item_type='File'`) or `send_conversation` (attachment IDs).

Upload confirmation must stay on the configured Canvas origin (scheme, host and
port). A confirmation outside that origin, or one requiring another redirect,
is refused. The file may already have reached storage; inspect Canvas before
retrying an unconfirmed upload.

---

### Accessibility

Two workflows: a built-in scanner (`scan_course_content_accessibility` → `fix_accessibility_issues`), and a UFIXIT-report pipeline (`fetch_ufixit_report` → `parse_ufixit_violations` → `format_accessibility_summary`).

The UFIXIT pipeline requires the UDOIT/UFIXIT add-on on your Canvas instance. Set `ACCESSIBILITY_CHECKERS=none` to leave those three tools unregistered (default: `ufixit`; `udoit` is an alias). The built-in scanner needs no add-on and is always available.

#### `scan_course_content_accessibility`
Scan course content for basic accessibility issues.

**Parameters:**
- `course_identifier`: Course code or ID
- `content_types` (optional): Comma-separated types to scan: `pages`, `assignments`, `discussions`, `syllabus` (default: "pages,assignments")

**Example:**
```
"Scan my course for accessibility problems"
```

**Returns:** Accessibility issues grouped by page/item, with auto-fixable flags.

---

#### `fix_accessibility_issues`
Auto-fix accessibility issues flagged as `auto_fixable` by the scanner. Run `scan_course_content_accessibility` first to see what will be fixed.

**Parameters:**
- `course_identifier`: Course code or ID
- `fix_types` (optional): Comma-separated fix types to apply (default: all of the below)
  - `th_scope`: Add `scope="col"` to `<th>` without scope
  - `low_contrast`: Fix white text on `#ff5f05` orange backgrounds
  - `legacy_designplus`: Migrate `kl_` classes to `dp-` equivalents
  - `redundant_alt_prefix`: Remove "image of" prefix from alt text
- `content_types` (optional): Comma-separated types to fix: `pages`, `assignments` (default: "pages")
- `dry_run` (optional): Preview changes without applying (default: **true**). Set false to apply.

Unreadable source content is reported as an error. A fix is reported as applied
only when reading the item back confirms the expected content. Failed or
unconfirmed updates carry an error and `applied: false`; review those results
before retrying.

**Example:**
```
"Fix the auto-fixable accessibility issues found in the scan"
```

---

#### `fetch_ufixit_report`
Fetch a UFIXIT accessibility report stored on a Canvas course page.

**Parameters:**
- `course_identifier`: Course code or ID
- `page_title` (optional): Title of the UFIXIT report page (default: "UFIXIT")

**Example:**
```
"Fetch the UFIXIT accessibility report for BADM 350"
```

**Returns:** Report content ready for `parse_ufixit_violations`.

---

#### `parse_ufixit_violations`
Parse UFIXIT report content into individual accessibility violations.

**Parameters:**
- `report_json`: JSON string from `fetch_ufixit_report`

**Example:**
```
"Parse this UFIXIT report into individual violations"
```

---

#### `format_accessibility_summary`
Format parsed violations into a human-readable summary grouped by severity.

**Parameters:**
- `violations_json`: JSON string from `parse_ufixit_violations`

**Example:**
```
"Summarize these accessibility violations"
```

---

### Roster & Groups

#### `list_users`
List users enrolled in a course.

**Parameters:**
- `course_identifier`: Course code or ID

**Example:**
```
"List the students enrolled in BADM 350"
```

**Returns:** Enrolled users with IDs and roles. Names are subject to anonymization settings.

---

#### `list_groups`
List all groups and their members for a course.

**Parameters:**
- `course_identifier`: Course code or ID

**Example:**
```
"Show the project groups in BADM 350"
```

---

### Privacy & Anonymization

See also the `ENABLE_DATA_ANONYMIZATION` setting in the [usage guidelines](#for-educators).

#### `get_anonymization_status`
HTTP statistics describe only the current request; they never include another
caller's activity. Local stdio statistics cover the local server session.
Get the server's current data anonymization configuration and statistics.

**Parameters:** none

**Example:**
```
"Is data anonymization enabled on this server?"
```

---

#### `create_student_anonymization_map`
Create a local CSV file mapping real student data to anonymous IDs for a course.

> **Local (stdio) servers only.** This tool refuses all HTTP calls without fetching identities or writing a file; run it on a local stdio server to create the map.

**Parameters:**
- `course_identifier`: Course code or ID

**Example:**
```
"Create an anonymization map for BADM 350"
```

**Returns:** Path to the CSV mapping file plus a summary of mapped students. Keep mapping files in `local_maps/` secure and never commit them to version control.

---

## Shared Tools (Both Students & Educators)

These tools work for both audiences, providing access to course content and information.

### Course Management

#### `list_courses`
List all enrolled courses.

**Parameters:**
- `include_concluded` (optional): Also return courses Canvas marks `completed`, not only `available` ones (default `false`). On its own it still keeps the active-enrollment filter, so a finished course whose enrollment has ended stays hidden.
- `include_all` (optional): Drop the active-enrollment filter (and, in the `educator` profile, the teacher-only filter) so inactive and concluded enrollments are listed (default `false`). On its own it still returns only `available` courses.

To list past courses, set both `include_concluded` and `include_all`.

**Example:**
```
"Show me my courses"
"What courses am I enrolled in?"
```

---

#### `get_course_details`
Get detailed course information including syllabus.

**Parameters:**
- `course_identifier`: Course code or ID

**Example:**
```
"Show me the syllabus for BADM 350"
"What's the course description for my Marketing class?"
```

> Note: `get_course_details` and `get_course_content_overview` return only a short
> syllabus preview. For the **complete** syllabus body, use `get_syllabus` below.

---

#### `get_syllabus`
Get the complete Canvas Syllabus tab content for a course. Unlike `get_course_content_overview` (which returns only a ~1000-character preview), this returns the full syllabus body, so later sections such as grading policies, weighting, and final-exam details remain accessible. It is complete by default: it is cut only if you pass the optional `max_chars` cap, and a cut is always marked. The tool declares a 500,000-character result size to Claude Code (see [Complete content](#complete-content-no-truncation)).

**Parameters:**
- `course_identifier`: Course code or ID
- `output_format` (optional): `text` (plain text, default), `html` (raw HTML body), or `both`
- `max_chars` (optional): Cap on returned characters per section. When exceeded, the content is truncated with an explicit `[truncated at N characters]` marker. Defaults to no truncation.

The output starts with the body's SHA-256, which `update_syllabus` accepts as `expect_body_sha256`.

**Example:**
```
"Get the full syllabus for BADM 350 including the grading policy"
"Show me the raw HTML of the CS101 syllabus"
```

---

#### `update_syllabus`
Write the Canvas Syllabus tab for a course. Educator-only — a student token cannot write a syllabus, so this tool is absent from the `student` profile.

Canvas keeps **no revision history** for `syllabus_body`, unlike a wiki page. Replacing a syllabus that already has content is therefore two calls: the first returns a preview of what would be lost plus a single-use `Confirmation token: <token>`, and writes nothing; the second, with `confirmation_token=<token>` and identical arguments, performs the write. Writing into an empty syllabus, appending, or prepending destroys nothing and is a single call.

After writing, the tool reads the syllabus back from Canvas and checks that what was sent is present. If Canvas accepted the request but the syllabus does not contain it — most often a token without `manage_course_content` — it reports a warning rather than success. The check compares visible text, not markup, because Canvas rewrites the body server-side: institutional themes inject `<link>`/`<script>` tags into every syllabus and the sanitizer drops attributes such as `rel="noopener"`. When Canvas does rewrite the HTML, the success message says so.

**Parameters:**
- `course_identifier`: Course code or ID
- `syllabus_body`: HTML for the syllabus. Canvas stores this as HTML; plain text is accepted but renders unformatted.
- `mode` (optional): `replace` (default) swaps the whole body, `append` adds to the end, `prepend` adds to the start
- `confirmation_token` (optional): Token from the preview call. Only required when replacing a syllabus that already has content.
- `expect_body_sha256` (optional): SHA-256 of the body when you read it, as printed by `get_syllabus`. The syllabus has no `updated_at`, so this is its drift check: the tool refuses, writing nothing, if the current body hashes differently.
- `find` / `replace` (optional): Edit one fragment of the current syllabus instead of sending `syllabus_body`; `find` must occur exactly once, and `mode` must be `replace`. A find/replace over existing content is still a replace, so it still previews and needs the token.
- `require` (optional): Strings that must already be present in the current syllabus, else the tool refuses.

The guards are independent of the confirmation token and are checked on both the preview call and the confirming call; the token binds the guard arguments too. A guarded write prints the previous and new body SHA-256 and is confirmed only if the stored syllabus equals the expected HTML (the full body, current+new for `append`, new+current for `prepend`, or the fetched body with the substitution) after whitespace normalization; otherwise it is unconfirmed. Calls without guards keep the visible-text check.

**Example:**
```
"Add a link to the course website at the top of the BADM 350 syllabus"
"Replace the CS101 syllabus with this HTML"
```

**Returns:** Confirmation that the syllabus was written and verified by reading it back. A replace over existing content first returns a preview plus a token.

---

#### `get_course_content_overview`
Get a comprehensive overview of course content including pages, modules, and syllabus in one call.

**Parameters:**
- `course_identifier`: Course code or ID
- `include_pages` (optional): Include pages information (default: true)
- `include_modules` (optional): Include modules and their items (default: true)
- `include_syllabus` (optional): Include syllabus content (default: true)

**Example:**
```
"Give me an overview of everything in BADM 350"
```

**Returns:** Structured overview of the course's pages, modules, and syllabus. The syllabus portion is a ~1000-character preview — use `get_syllabus` for the full body. Module item counts cover the first 10 modules only; the output states how many modules were analyzed out of the total (`Modules Analyzed for Items: 10 of 25`) and notes any module whose items could not be read. Use `list_module_items` for the rest. When the overview shows only the 5 most recent pages, the first 3 modules, or a cut syllabus preview, it says so and names the tool that lists or reads the rest (`list_pages`, `list_modules`, `list_module_items`, `get_syllabus`).

---

### Content Access

#### `list_pages`
List pages in a course.

**Parameters:**
- `course_identifier`: Course code or ID
- `sort` (optional): Sort by title, created_at, or updated_at
- `published` (optional): Filter by published status

**Example:**
```
"Show me all pages in BADM 350"
"List published pages for my course"
```

---

#### `get_page_content`
Read the full content of a course page.

**Parameters:**
- `course_identifier`: Course code or ID
- `page_url_or_id`: Page URL or ID

**Example:**
```
"Show me the Week 1 Overview page"
"Read the Course Policies page for HIST 202"
```

---

#### `get_page_details`
Get detailed page metadata.

**Parameters:**
- `course_identifier`: Course code or ID
- `page_url_or_id`: Page URL or ID

---

#### `get_front_page`
Get the front page content for a course.

**Parameters:**
- `course_identifier`: Course code or ID

**Example:**
```
"What's on the course front page?"
```

**Returns:** Front page title and full content body.

---

### Modules

Modules are Canvas's primary content organization system, allowing you to structure course content into ordered units with prerequisites and completion requirements.

#### `get_course_structure`
Get the complete course module structure as a JSON tree. Returns all modules with their items in a single call, plus summary statistics. Ideal for course auditing, QC checks, and structure cloning.

**Parameters:**
- `course_identifier`: Course code or ID
- `include_unpublished` (optional): Include unpublished modules/items (default: true)

**Example:**
```
"Show me the full structure of BADM 350"
"Get the module tree for my course"
```

**Returns:** JSON with `course_id`, `modules` array (each with nested `items`), and `summary` object with counts for total modules, items, unpublished items, empty modules, and item type breakdown.

---

#### `list_modules`
List all modules in a course.

**Parameters:**
- `course_identifier`: Course code or ID
- `include_items` (optional): Include item summary for each module (default: false)
- `search_term` (optional): Filter modules by name

**Example:**
```
"Show me all modules in BADM 350"
"List modules with their items"
```

---

#### `list_module_items`
List the items within a specific module, including pages.

**Parameters:**
- `course_identifier`: Course code or ID
- `module_id`: The module ID
- `include_content_details` (optional): Include additional content details (default: true)

**Example:**
```
"What's inside the 'Week 2' module?"
```

**Returns:** Items in the module with types, titles, and IDs.

---

#### `create_module`
Create a new module in a course.

**Parameters:**
- `course_identifier`: Course code or ID
- `name`: Module name (required)
- `position` (optional): Position in module list (1-indexed)
- `unlock_at` (optional): Date/time when module unlocks (ISO 8601)
- `require_sequential_progress` (optional): Students must complete items in order
- `prerequisite_module_ids` (optional): Comma-separated IDs of prerequisite modules
- `published` (optional): Whether module is published (default: true)

**Example:**
```
"Create a module called 'Week 1: Introduction' in BADM 350"
"Add a new module 'Final Project' at position 10"
```

---

#### `update_module`
Update an existing module's settings.

**Parameters:**
- `course_identifier`: Course code or ID
- `module_id`: Module ID to update
- `name` (optional): New name
- `position` (optional): New position
- `unlock_at` (optional): New unlock date, or empty string to remove
- `require_sequential_progress` (optional): Sequential progress requirement
- `prerequisite_module_ids` (optional): New prerequisites, or empty to clear
- `published` (optional): Published status

**Example:**
```
"Rename module 12345 to 'Unit 2: Advanced Topics'"
"Unpublish module 67890"
```

---

#### `delete_module`
Delete a module from a course. Two-step: preview first, then confirm with the token.

**Parameters:**
- `course_identifier`: Course code or ID
- `module_id`: Module ID to delete
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Note:** This removes the module organization only. The actual content (pages, assignments, etc.) is NOT deleted.

**Example:**
```
"Delete module 12345 from BADM 350"
```

---

#### `add_module_item`
Add an item to a module.

**Parameters:**
- `course_identifier`: Course code or ID
- `module_id`: Module ID to add item to
- `item_type`: One of: File, Page, Discussion, Assignment, Quiz, SubHeader, ExternalUrl, ExternalTool
- `content_id` (optional): Canvas ID of content (required for File, Discussion, Assignment, Quiz, ExternalTool)
- `title` (optional): Title for the item (required for SubHeader, ExternalUrl)
- `position` (optional): Position within the module
- `indent` (optional): Indentation level (0-4)
- `page_url` (optional): Page URL slug (required for Page type)
- `external_url` (optional): URL (required for ExternalUrl type)
- `new_tab` (optional): Open external links in new tab
- `completion_requirement_type` (optional): must_view, must_submit, must_contribute, min_score, must_mark_done
- `completion_requirement_min_score` (optional): Minimum score (for min_score type)

**Example:**
```
"Add assignment 123 to module 456"
"Add a subheader 'Required Readings' to module 789"
"Add the syllabus page to the first module"
```

---

#### `update_module_item`
Update an existing module item.

**Parameters:**
- `course_identifier`: Course code or ID
- `module_id`: Module ID containing the item
- `item_id`: Item ID to update
- `title` (optional): New title
- `position` (optional): New position
- `indent` (optional): New indent level (0-4)
- `external_url` (optional): New URL (ExternalUrl items)
- `new_tab` (optional): Open in new tab
- `completion_requirement_type` (optional): New completion type, or empty to remove
- `completion_requirement_min_score` (optional): New min score
- `published` (optional): Published status
- `move_to_module_id` (optional): Move item to different module

**Example:**
```
"Move item 111 to module 222"
"Set completion requirement to 'must_view' for item 333"
```

---

#### `delete_module_item`
Remove an item from a module. Two-step: preview first, then confirm with the token.

**Parameters:**
- `course_identifier`: Course code or ID
- `module_id`: Module ID containing the item
- `item_id`: Item ID to remove
- `confirmation_token` (optional): Token from the preview call; omit to preview

**Note:** This only removes the item from the module. The actual content is NOT deleted.

**Example:**
```
"Remove item 12345 from module 67890"
```

---

### Page Settings

#### `update_page_settings`
Update page settings without changing content (publish/unpublish, front page, editing roles).

**Parameters:**
- `course_identifier`: Course code or ID
- `page_url_or_id`: Page URL slug or ID
- `published` (optional): True to publish, False to unpublish
- `front_page` (optional): True to set as course front page
- `editing_roles` (optional): Who can edit - teachers, students, members, or public
- `notify_of_update` (optional): True to notify users of the update

**Example:**
```
"Unpublish the Week 10 page in BADM 350"
"Set the syllabus page as the front page"
"Allow students to edit the collaborative notes page"
```

**Note:** The front page cannot be unpublished. To unpublish it, first set another page as the front page.

---

#### `bulk_update_pages`
Update settings for multiple pages at once.

**Parameters:**
- `course_identifier`: Course code or ID
- `page_urls`: Comma-separated list of page URL slugs
- `published` (optional): True to publish all, False to unpublish all
- `editing_roles` (optional): Who can edit
- `notify_of_update` (optional): True to notify users

**Example:**
```
"Unpublish all the draft pages: draft-1, draft-2, draft-3"
"Publish pages week-1, week-2, week-3 in my course"
```

**Note:** front_page is not supported in bulk updates (only one page can be front page).

---

### Files

For uploading files (educator-only), see [File Management](#file-management) under Educator Tools.

#### `list_course_files`
List files in a course with optional search.

**Parameters:**
- `course_identifier`: Course code or ID
- `search_term` (optional): Filter files by name
- `sort` (optional): Sort field: `name`, `size`, `created_at`, `updated_at`, `content_type` (default: updated_at)
- `order` (optional): `asc` or `desc` (default: desc)

**Example:**
```
"List the PDF files in this course"
```

**Returns:** Course files with IDs, names, sizes, and folders.

---

#### `download_course_file`
Download a course file to the local filesystem of the machine running the MCP server.

Both file download tools send Canvas credentials only to the configured Canvas
origin (scheme, host and port). Separate file hosts are fetched without Canvas
credentials, using the download URL's signed parameters. After a redirect leaves
Canvas, the rest of that download stays unauthenticated, including a redirect
back to Canvas. A separate file host that requires the Canvas token will fail
rather than receive it.

> **Windows permissions:** Owner-only access is not enforced. Files inherit the
> destination folder's Windows permissions, including when using the default
> temporary folder, so other local users may be able to read them. Use a folder
> with verified private Windows permissions, or `read_course_file` to avoid
> saving a local copy. Every successful Windows download includes this warning.
> On POSIX systems, new files are created with owner-only permissions (`0o600`).

> **Local (stdio) servers only.** The write lands on the *server's* filesystem,
> which a remote caller cannot read anyway, so the tool refuses over HTTP and
> points at `read_course_file` instead. It also never overwrites: the
> destination is created exclusively, so a Canvas file named e.g. `.zshrc`
> cannot clobber a real file in the chosen directory.

**Parameters:**
- `course_identifier`: Course code or ID
- `file_id`: Canvas file ID (find it with `list_course_files` or `list_module_items`)
- `save_directory` (optional): Local directory to save to (default: system temp dir, must exist)

**Example:**
```
"Download the syllabus PDF from the course files"
```

**Returns:** Local path of the downloaded file with size and content type. Errors
if the destination already exists rather than overwriting it.

---

#### `read_course_file`
Read a course file and return its content directly in the response as base64. Unlike `download_course_file`, nothing is written to the server's filesystem, so this works when the MCP server runs on a different machine than the client.

**Parameters:**
- `course_identifier`: Course code or ID
- `file_id`: Canvas file ID (find it with `list_course_files` or `list_module_items`)
- `max_size_mb` (optional): Maximum file size in MB to read (default: 25). Clamped server-side to `READ_FILE_MAX_SIZE_MB` (default 100); larger files are rejected to avoid excessive memory usage.

**Example:**
```
"Read the rubric spreadsheet from course files"
```

**Returns:** File content as base64 with name, size, and content type.

---

### Conversations (Inbox)

#### `list_conversations`
List Canvas inbox conversations for the current user.

**Parameters:**
- `scope` (optional): `unread` (default), `starred`, `sent`, `archived`, or `all`
- `filter_ids` (optional): Conversation IDs to filter by
- `filter_mode` (optional): `and` (default) or `or` for `filter_ids`
- `include_participants` (optional): Include participant info (default: true)
- `include_all_ids` (optional): Include all participant IDs (default: false)

**Example:**
```
"Show my Canvas inbox"
```

**Returns:** One page of conversations (Canvas's default page size) with participants, subjects, and read state. `returned` is the number of conversations in this response (`count` is kept as an alias); `more_available` is `true` when Canvas has further pages that were not fetched, with a `note` saying so. Narrow with `scope` or `filter_ids` to reach older conversations. With `include_all_ids=true`, the result also carries `conversation_ids` (every matching ID, per Canvas) and `total`.

---

#### `get_conversation_details`
Get a full conversation thread with its messages. Viewing never marks the
conversation read; use `mark_conversations_read` for that.

**Parameters:**
- `conversation_id`: Conversation ID
- `include_messages` (optional): Include all messages (default: true)

**Example:**
```
"Show me the full thread of conversation 555"
```

---

#### `get_unread_count`
Get the number of unread conversations.

**Parameters:** none

**Example:**
```
"How many unread Canvas messages do I have?"
```

---

#### `mark_conversations_read`
Mark multiple conversations as read.

**Parameters:**
- `conversation_ids`: List of conversation IDs to mark as read

**Example:**
```
"Mark conversations 12, 13, and 14 as read"
```

**Returns:** Per-conversation success/failure summary.

---

### Announcements

#### `list_announcements`
View course announcements.

**Parameters:**
- `course_identifier`: Course code or ID

**Example:**
```
"Show me recent announcements"
"What are the latest announcements in BADM 350?"
```

---

### Discussions

#### `list_discussion_topics`
View discussion forums in a course. Returns discussion topics only — announcements
are a separate Canvas collection and are excluded unless you opt in.

**Parameters:**
- `course_identifier`: Course code or ID
- `include_announcements` (optional, default `false`): Also list the course's
  announcements alongside its discussion topics. Each entry is labelled
  `Type: Announcement` or `Type: Discussion`. To list announcements on their
  own, use [`list_announcements`](#list_announcements) instead.
- `group_id` (optional): Canvas group ID, to read a discussion inside a group
  space instead of the course. Discussions that students start in a group exist
  only there. The group must belong to the course.

Without `group_id` this lists course-level topics only. Topics that students
start inside a group space are missing; use
[`list_group_discussion_topics`](#list_group_discussion_topics) to find them.

When Canvas reports a non-null `anonymous_state` for a topic
(`partial_anonymity` or `full_anonymity`), the entry shows an `Anonymity:` line.
`list_group_discussion_topics` does the same.

**Anonymous topics:** Canvas's REST API answers 404 for anonymous topics
(partial or full anonymity), although the topic list includes them. When
`get_discussion_topic_details`, `list_discussion_entries`,
`get_discussion_with_replies` or `get_discussion_entry_details` gets a 404, the
tool checks the topic list of the same course (or group). If the topic is
listed, the tool explains the REST limitation and links to Canvas by default. With
`DISCUSSION_GRAPHQL_ENABLED=true` (operator opt-in), it reads through Canvas GraphQL and returns the same
output as for any other topic; anonymous posts show only their anonymous alias.
Pin status is unavailable in the fixed GraphQL query and is omitted. Entry read
state is reported as unknown. `raw_dates=True` explicitly reports unavailable
scheduling/assignment/checkpoint metadata on this path. Reaching the GraphQL
page cap returns an incomplete-result error rather than partial content.
A topic read this way is remembered for ten minutes, so later reads go straight
to GraphQL. If GraphQL fails too, the tool says the topic exists, that REST does
not serve it, and to open it in the Canvas UI. A 404 for a topic that is not
listed is reported as not found.

**Example:**
```
"What discussions are active in my course?"
"Show me discussion topics for ENGL 101"
```

---

#### `list_group_discussion_topics`
List the discussion topics inside every group space of a course in one call.
Each topic is marked either as a group copy of a course topic or as started in
the group itself, with its entry count. Read a topic's posts with
`list_discussion_entries` or `get_discussion_with_replies`, passing its `group_id`.

**Parameters:**
- `course_identifier`: Course code or ID
- `group_category_id` (optional): Only include groups in this group set
  (default: all groups in the course)

**Example:**
```
"Which project groups started their own discussions?"
```

---

#### `get_discussion_topic_details`
Get details about a specific discussion.

**Parameters:**
- `course_identifier`: Course code or ID
- `topic_id`: Discussion topic ID
- `group_id` (optional): Canvas group ID, to read a discussion inside a group
  space instead of the course. Discussions that students start in a group exist
  only there. The group must belong to the course.
- `raw_dates` (optional, default `false`): append a JSON block with the topic's
  `delayed_post_at`, `lock_at`, `todo_date`, `is_checkpointed` and, for a graded
  discussion, its assignment's dates and checkpoint dates as Canvas returns them.
  No extra request. The topic endpoint does not return `all_dates`; use
  `get_assignment_details` with `raw_dates` for section and override dates.

For a course topic (no `group_id`) the output includes the message's SHA-256,
which `update_discussion_topic` accepts as `expect_body_sha256` (topics have no
`updated_at`).

---

#### `list_discussion_entries`
View posts in a discussion. By default each post is a short preview and the
output says so; with `include_full_content=true` every post, and every reply
when `include_replies=true`, is returned complete.

**Parameters:**
- `course_identifier`: Course code or ID
- `topic_id`: Discussion topic ID
- `include_full_content` (optional): Return the complete text of every entry and reply (default: false)
- `include_replies` (optional): Fetch replies for each entry (default: false)
- `group_id` (optional): Canvas group ID, to read a discussion inside a group
  space instead of the course. Discussions that students start in a group exist
  only there. The group must belong to the course.

**Example:**
```
"Show me posts in the Week 5 discussion"
```

---

#### `get_discussion_with_replies`
Get every discussion entry in full, never cut, optionally with all its replies
(also complete), in one call. Shows the topic title, not its body
(`get_discussion_topic_details` has the body).

**Parameters:**
- `course_identifier`: Course code or ID
- `topic_id`: Discussion topic ID
- `include_replies` (optional): Fetch detailed replies for all entries (default: false)
- `group_id` (optional): Canvas group ID, to read a discussion inside a group
  space instead of the course. Discussions that students start in a group exist
  only there. The group must belong to the course.

**Example:**
```
"Get the whole Week 3 discussion including replies"
```

---

#### `get_discussion_entry_details`
Read a specific discussion post.

**Parameters:**
- `course_identifier`: Course code or ID
- `topic_id`: Discussion topic ID
- `entry_id`: Post ID
- `group_id` (optional): Canvas group ID, to read a discussion inside a group
  space instead of the course. Discussions that students start in a group exist
  only there. The group must belong to the course.

**Example:**
```
"Show me the first post in the introduction discussion"
```

---

#### `post_discussion_entry`
Create a new discussion post.

**Parameters:**
- `course_identifier`: Course code or ID
- `topic_id`: Discussion topic ID
- `message`: Post content

---

### Complete content (no truncation)

Tools whose job is to return one complete piece of Canvas content never cut it
(`list_discussion_entries` shows short previews unless you pass
`include_full_content=true`), and declare `_meta: {"anthropic/maxResultSizeChars": 500000}` in `tools/list`
(Claude Code's ceiling; without it Claude Code caps a tool result near 25k
tokens). Other clients ignore the key. The tools: `get_page_content`,
`get_syllabus`, `get_front_page`, `get_assignment_details`,
`get_discussion_topic_details`, `get_discussion_entry_details`,
`get_discussion_with_replies`, `list_discussion_entries`,
`get_conversation_details`, `get_my_submission`, `get_quiz_details`,
`get_rubric`, and `get_rubric_assessment`. The one exception to "never cut" is `get_syllabus`'s
`get_conversation_details`, `get_my_submission`, `get_calendar_event`, `get_rubric`,
and `get_rubric_assessment`. The one exception to "never cut" is `get_syllabus`'s
optional `max_chars`: without it the syllabus is complete, and with it a cut is
marked `[truncated at N characters]`.

Listing and overview tools may still preview long text, but only where a
full-content tool exists, and the output names it when a preview was shortened
(`get_course_content_overview` -> `get_syllabus`, `list_pages`, `list_modules`;
`list_my_announcements` and `get_my_activity_stream` -> the item's own tool;
`list_rubrics` -> `get_rubric`; `list_discussion_entries` without
`include_full_content` -> `include_full_content=True`).

---

## Developer Tools

These tools help developers discover, explore, and execute Canvas code execution API operations.

### Tool Discovery

#### `search_canvas_tools`
Search and discover available Canvas tools by keyword — both the registered
MCP tools (the Python tools like `list_peer_reviews`,
`create_assignment`, called directly) and the TypeScript code execution API
operations (used from `execute_typescript`). Matches against tool name and
description.

**Parameters:**
- `query` (optional): Search term to filter tools. Empty string returns all tools. Examples: "peer review", "grading", "assignment", "discussion", "bulk"
- `detail_level` (optional): How much information to return. Default: "signatures"
  - `"names"`: Just tool names / file paths (most efficient for quick lookups)
  - `"signatures"`: Names/paths + short descriptions + function signatures (recommended)
  - `"full"`: Fuller descriptions for MCP tools (capped length) and code API file content capped at 2,000 characters per match

**Example:**
```
"Search for peer review tools"
"Search for grading tools in the code API"
"What bulk operations are available?"
"Show me all code API tools"
"Find discussion-related operations"
```

**Returns:** Response schema version `2`. A successful search returns JSON with
`schema_version`, `query`, `detail_level`, `count`, and two labeled sections —
`mcp_tools` (registered MCP tools) and `code_execution_api` (TypeScript code API
modules) — each with its own `count` and `tools` array. The pre-v1.10 flat
top-level `tools` key no longer exists; scripted clients should branch on
`schema_version`. A no-match response still includes `schema_version: 2` and
reports the message plus `mcp_tools_searched` instead of empty result sections.

**Usage Tips:**
- Use empty query (`""`) to list all available tools
- Use `"signatures"` detail level for most tasks (default)
- Use `"names"` when you just need a quick overview
- Use `"full"` only when you need to see complete implementation details

**Example Direct Usage:**
```typescript
// Search for peer-review tools across both MCP tools and the code API
search_canvas_tools("peer review", "signatures")

// Search for grading-related tools with signatures
search_canvas_tools("grading", "signatures")

// List all available tools (names only)
search_canvas_tools("", "names")

// Get full implementation details for bulk operations
search_canvas_tools("bulk", "full")
```

---

#### `list_code_api_modules`
List all available TypeScript modules in the code execution API.

**Parameters:** None

**Example:**
```
"What TypeScript modules are available?"
"List all code API modules"
"Show me the available code execution operations"
```

**Returns:** Formatted list of all TypeScript files organized by category (grading, assignments, courses, discussions, etc.) with import paths.

**Usage Tips:**
- Use this for a quick overview of all available operations
- Results show the exact import paths to use in `execute_typescript`
- Organized by category for easy navigation

---

### Code Execution

#### `execute_typescript`
Execute TypeScript code in a Node.js environment with access to Canvas API credentials.

This tool can reduce model-context use by processing bulk items locally and returning only selected output. Actual savings depend on the workload and AI client.

**Parameters:**
- `code`: TypeScript code to execute. Can import from './canvas/*' modules.
- `timeout` (optional): Maximum execution time in seconds (default: 120)

**Example:**
```
"Grade all 90 Jupyter notebook submissions using bulk grading"
"Send reminders to all students who haven't submitted"
"Analyze discussion participation across all students"
```

**Example Code:**
```typescript
import { bulkGrade } from './canvas/grading/bulkGrade.js';

await bulkGrade({
  courseIdentifier: "60366",
  assignmentId: "123",
  gradingFunction: (submission) => {
    // This runs locally - no token cost!
    const notebook = submission.attachments?.find(
      f => f.filename.endsWith('.ipynb')
    );

    if (!notebook) return null;

    return {
      points: 100,
      rubricAssessment: { "_8027": { points: 100 } },
      comment: "Great work!"
    };
  }
});
```

**Returns:** Combined stdout and stderr from execution, or error message if failed.

**Platform Support:**
- **Local sandbox (default without a container runtime)**: Runs `node` directly under its permission model. Needs Node.js 22.18 or later; on an older Node the tool refuses to run and says why. TypeScript goes through Node's type stripping, so import types with `import type` and avoid enums and namespaces.
- **Container sandbox and `ENABLE_TS_SANDBOX=false`**: Use `tsx`. On macOS/Linux that is `npx tsx`; on Windows the tsx CLI entry point is located via `shutil.which` or `%APPDATA%\npm\node_modules\tsx\dist\cli.mjs` and invoked via `node` to avoid `.cmd` batch wrapper limitations

**Security:**
- Code runs in a temporary file that is deleted after execution
- Inherits Canvas API credentials from server environment
- Timeout enforced to prevent runaway processes
- In local sandbox mode, Node's permission model lets the code read only the code API, and refuses file writes, child processes, worker threads and native addons. Inherited `NODE_OPTIONS` is dropped, so it cannot widen those limits
- Local sandbox controls are defense in depth, not an OS boundary; the code keeps the Canvas token, outbound network blocking is best-effort, and strict egress control requires external isolation (see [issue #157](https://github.com/vishalsachdev/canvas-mcp/issues/157))

**Token Efficiency:**
- **Traditional approach**: Tool-by-tool processing may return each submission to the model
- **Code execution approach**: Per-item work runs locally and only selected output returns

**Usage Tips:**
- First use `search_canvas_tools` or `list_code_api_modules` to discover available operations
- Import operations from './canvas/*' paths (e.g., './canvas/grading/bulkGrade.js')
- Processing happens locally - only results flow back to Claude's context
- Best for bulk operations, large datasets, and complex analysis
- Traditional tools still best for simple queries and small datasets

---

## Tool Usage Guidelines

### For Students

1. **Be specific**: Use course codes when possible (e.g., "BADM 350" instead of "my business class")
2. **Combine queries**: "Show me my grades and what's due this week"
3. **Check regularly**: Use for daily planning and weekly organization
4. **No setup needed**: Student tools access only your data - no special configuration required

### For Educators

1. **Enable anonymization**: Set `ENABLE_DATA_ANONYMIZATION=true` in `.env` for FERPA-conscious data handling; this control does not by itself establish compliance
2. **Use course codes**: Be specific about which course (e.g., "badm_350_120251_246794")
3. **Leverage automation**: Use messaging and reminder tools for routine communications
4. **Combine analytics**: Request multiple analytics in one query for comprehensive insights
5. **Protect mapping files**: Keep `local_maps/` folder secure - never commit to version control

### General Best Practices

- **Ask follow-up questions**: Claude remembers context within a conversation
- **Request summaries**: "Summarize..." for quick overviews
- **Be conversational**: Natural language works better than rigid commands
- **Check tool output**: Review the data Claude retrieves before taking action

---

## Known API Limitations

Some Canvas API endpoints have bugs or design issues that prevent certain operations from working correctly.

### Rubric API Issues

| Tool | Status | Issue | Reference |
|------|--------|-------|-----------|
| `update_rubric` | Guarded full replacement | Requires complete existing criterion/rating IDs, explicit association ID, preview/confirmation, and read-back verification |

**Rubric Editing:**
1. Use `update_rubric` for ID-preserving edits to existing text and points.
2. Use the Canvas UI for criterion/rating additions or removals.
3. Copy rubrics between courses with "Find a Rubric" in the rubric editor.

**Working Rubric Tools:**
- `create_rubric` - Create a new rubric with defined criteria and ratings
- `update_rubric` - Safely edit an existing rubric without re-keying its criteria/ratings
- `create_rubric_from_csv` - Create a rubric using a CSV file upload
- `list_rubrics` - List rubrics in a course
- `get_rubric` - View rubric criteria and points (by rubric_id or assignment_id)
- `get_rubric_assessment` - View a student's rubric assessment
- `associate_rubric` - Link rubric to assignment
- `grade_with_rubric` - Grade single submission
- `bulk_grade_submissions` - Efficient batch grading

---

## Need Help?

- **Student Guide**: https://canvas-mcp.illinihunt.org/student-guide.html
- **Educator Guide**: https://canvas-mcp.illinihunt.org/educator-guide.html
- **Main README**: [README.md](../README.md)
- **Development Guide**: [CLAUDE.md](../CLAUDE.md)
- **GitHub Issues**: [Report issues](https://github.com/vishalsachdev/canvas-mcp/issues)

## Canvas OAuth scopes

For scoped Developer Key pilots, see the [endpoint scope inventory and validation matrix](oauth/README.md). This documents current API calls; it does not add OAuth infrastructure or replace personal API-token authentication.


## Optional Kaltura Media Gallery

Read course recordings and their existing captions through a Canvas LTI 1.3
Media Gallery launch. Both tools are shared across role profiles and absent by
default. The Canvas bearer token is used only by the existing Canvas API client;
the KAF web session and playback KS are temporary, per-call and kept in memory.
No Kaltura password, admin secret or browser cookie export is needed.

Configure the server environment and restart the MCP client:

```dotenv
KALTURA_ENABLED=true
KALTURA_KAF_URL=https://media.example.edu
KALTURA_EXTERNAL_TOOL_ID=12345
# Default caption-delivery origin; override for a supported regional deployment:
KALTURA_CAPTION_BASE_URL=https://cfvod.kaltura.com
```

The origin and tool ID must come from your institution's actual Canvas Kaltura
installation. Tool IDs are not portable across institutions. KAF and caption
origin settings accept HTTPS origins without credentials, paths or queries.
This adapter supports HTTPS on the standard port. It checks redirect targets
before sending requests and refuses cross-origin POST replay. The caption API
host extracted from the player must belong to `kaltura.com`; self-hosted Kaltura
API domains and LTI 1.1 launches are not supported.

### `list_course_media`

| Parameter | Default | Meaning |
|---|---|---|
| `course_identifier` | required | Course code or numeric Canvas course ID |
| `external_tool_id` | configured ID | Override `KALTURA_EXTERNAL_TOOL_ID` for this call |
| `max_entries` | `100` | Maximum recordings, from 1 to 500 |

Returns JSON with `courseId`, `externalToolId`, `galleryId`, `count`,
`totalCount`, `truncated` and `entries` (entry ID, fenced title and duration).
`truncated` is true when more recordings exist or completeness is unknown.

### `get_media_transcript`

| Parameter | Default | Meaning |
|---|---|---|
| `course_identifier` | required | Course code or numeric Canvas course ID |
| `entry_id` | required | Entry ID from `list_course_media` |
| `external_tool_id` | configured ID | Override `KALTURA_EXTERNAL_TOOL_ID` for this call |
| `language_code` | `en` | Preferred caption language |
| `include_timestamps` | `false` | Return WebVTT instead of plain text |

Returns entry/gallery/track metadata and a fenced transcript. If the preferred
language is unavailable, chooses the default or another available track and
reports its language. Errors cover missing captions, denied access, unsupported
launch pages and network failures; secrets and remote error bodies are not
included. Each call has a 120-second operation timeout. HTTP responses and the
combined segmented transcript are capped at 8 MiB, a playlist at 100 segments, and caption-track discovery at 500 tracks.

This reads existing caption tracks; it does not create captions, transcribe
uncaptioned audio, upload media or change course content. KAF HTML/player formats
vary and may change independently of Canvas. The initial implementation comes
from a UCSD-specific fork; automated tests use synthetic institutions. Portability
to a second real institution remains unverified. Instructor names and personal
information spoken in a recording remain in its transcript; the Canvas JSON
anonymizer does not process external Kaltura text. All media text is fenced as
untrusted content at the MCP output boundary.
