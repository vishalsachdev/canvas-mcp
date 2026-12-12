<p align="center">
  <img src="docs/canvas-mcp-header.png" alt="Canvas MCP — AI tools for Canvas LMS" width="800">
</p>

# Canvas MCP Server

> **Live Canvas access: check authorization first.** Canvas MCP is an independent open-source project, not an Instructure product.
> [Instructure’s API Policy](https://www.instructure.com/policies/canvas-api-policy) requires that API use be authorized by Instructure. Section 3(a) prohibits use without an active Integration Tier Partnership subscription on an Instructure Order Form, or Instructure’s express permission, and section 3(j) prohibits access through MCP servers that Instructure has not approved. Read the policy itself; this note is not legal advice.
> If you run your own installation, confirm that Instructure and your institution authorize your use before connecting. The maintainers cannot obtain approval for you.
> A token, local installation, read-only mode or the MIT license does not establish that authorization.
> For offline evaluation, use mock responses and synthetic data. [Access and privacy guidance](https://canvas-mcp.illinihunt.org/policy.html).

<!--mcp-name: io.github.vishalsachdev/canvas-mcp-->

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT) [![skills.sh](https://img.shields.io/badge/skills.sh-canvas--mcp-blue)](https://skills.sh)

MCP server for Canvas LMS with **up to 131 tools** and **8 agent skills**. Designed for Claude Desktop, Cursor, Codex, Windsurf, and [40+ other agents](https://skills.sh); setup and capabilities vary by client.

## Access requirements

Live setup instructions are paused. See the [access and privacy notice](https://canvas-mcp.illinihunt.org/policy.html). Local execution can still send tool results to an AI provider. Review data handling and authorization before use.

## Project status: maintenance mode

Since December 11, 2026, the project accepts only security fixes, dependency updates and fixes that protect data on existing installations. It does not accept new tools, hosting guides or sign-in methods while live setup is paused. Please open an issue before you start a pull request.

## For AI Agents

<!--
  INLINE AGENT GUIDE: Intentionally duplicates AGENTS.md content.
  WHY: Agents often can't fetch raw.githubusercontent.com or GitHub blob pages.
  MAINTENANCE: When updating tools, also update AGENTS.md (source of truth).
  See CLAUDE.md "Documentation Maintenance" for full guidelines.
-->

Canvas MCP provides **up to 131 tools** for interacting with Canvas LMS; the default profile registers fewer, and optional feature-gated tools can raise the total to 131. Tools are organized by user type:

<details>
<summary><strong>Student Tools</strong> (click to expand)</summary>

| Tool | Purpose | Example Prompt |
|------|---------|----------------|
| `get_my_upcoming_assignments` | Due dates for next N days | "What's due this week?" |
| `get_my_todo_items` | Canvas TODO list | "Show my TODO list" |
| `get_my_submission_status` | Submitted vs missing | "Have I submitted everything?" |
| `get_my_course_grades` | Current grades | "What are my grades?" |
| `get_my_peer_reviews_todo` | Pending peer reviews | "What peer reviews do I need to do?" |
| `list_my_announcements` | Announcements across all active courses | "What did my professors announce this week?" |
| `get_my_activity_stream` | Recent activity grouped by kind | "What's new in Canvas?" |
| `list_my_groups` | Your groups, with course and group IDs | "Which project team am I on in BADM 350?" |
| `get_group_members` | Members of one of your groups (no emails) | "Who is in my project group?" |
| `list_group_files` | Files stored in one of your groups | "What files has my group uploaded?" |
| `list_quizzes` | Classic and New Quizzes in a course, with dates and your submission state (read-only) | "What quizzes do I have in CS 161?" |
| `get_quiz_details` | One quiz's settings plus your attempts used and remaining (read-only) | "How many attempts do I have left on Quiz 3?" |
| `list_calendar_events` | Calendar events and due dates across courses | "What is on my calendar next week?" |
| `get_calendar_event` | One calendar event in full | "Show me the details of that exam event" |
| `list_planner_notes` | Your own planner notes | "What notes are on my planner this week?" |

</details>

<details>
<summary><strong>Educator Tools</strong> (click to expand)</summary>

| Tool | Purpose | Example Prompt |
|------|---------|----------------|
| `list_assignments` | All assignments in course | "Show assignments in BADM 350" |
| `create_course_groups` | Preview and confirm a new group set, groups and memberships from CSV | "Create project groups from these Canvas user IDs" |
| `resume_course_group_creation` | Preview and confirm remaining work from a prior group run; refuse membership conflicts | "Resume the group run after resolving these conflicts" |
| `create_assignment` | Create new assignment | "Create an assignment due Jan 26 with online text submission" |
| `update_assignment` | Update existing assignment | "Change the due date for Assignment 3 to Feb 15" |
| `list_submissions` | Student submissions | "Who submitted Assignment 3?" |
| `get_student_submission` | One student’s text and visible comments; requires grading permission and preserves redaction | "Read student 123’s submission for Assignment 3" |
| `bulk_grade_submissions` | Grade multiple at once | "Grade these 10 students" |
| `get_assignment_analytics` | Performance stats | "Show analytics for Quiz 2" |
| `send_conversation` | Message students | "Message students who haven't submitted" |
| `create_announcement` | Post announcements | "Announce the exam date change" |
| **Module Management** | | |
| `create_module` | Create course module | "Create a module for Week 5" |
| `update_module` | Update module settings | "Rename the midterm module" |
| `add_module_item` | Add content to module | "Add the syllabus page to Week 1" |
| `delete_module` | Remove a module | "Delete the empty test module" |
| **Page & Content** | | |
| `create_page` | Create course page | "Create a page for office hours" |
| `edit_page_content` | Update page content | "Update the syllabus page" |
| `update_page_settings` | Publish/unpublish pages | "Publish all Week 3 pages" |
| `bulk_update_pages` | Batch page operations | "Unpublish all draft pages" |
| **File Management** | | |
| `upload_course_file` | Upload local file to Canvas | "Upload syllabus.pdf to the course" |

</details>

<details>
<summary><strong>Shared Tools</strong> (click to expand)</summary>

| Tool | Purpose |
|------|---------|
| `list_courses` | All enrolled courses |
| `get_course_details` | Course info + syllabus |
| `list_pages` | Course pages |
| `get_page_content` | Read page content |
| `list_modules` | List course modules |
| `list_module_items` | Items within a module |
| `list_discussion_topics` | Discussion forums |
| `list_discussion_entries` | Posts in a discussion |
| `post_discussion_entry` | Add a discussion post |
| `reply_to_discussion_entry` | Reply to a post |

</details>

<details>
<summary><strong>Learning Designer Tools</strong> (course design & QC)</summary>

| Tool | Purpose | Example Prompt |
|------|---------|----------------|
| `get_course_structure` | Full module→items tree as JSON | "Show me the structure of CS 101" |
| `scan_course_content_accessibility` | WCAG violation scanner (20 checks: headings, tables, links, contrast, alt text, captions, DesignPLUS) | "Audit accessibility for BADM 350" |
| `fetch_ufixit_report` | Institutional accessibility report | "Pull the UFIXIT report for this course" |
| `parse_ufixit_violations` | Extract structured violations | "Parse the UFIXIT violations" |
| `format_accessibility_summary` | Readable violation report | "Summarize the accessibility issues" |

**Skills:** `canvas-course-qc` (pre-semester audit), `canvas-accessibility-auditor` (WCAG-oriented review), `canvas-course-builder` (scaffold courses from specs/templates).

</details>

<details>
<summary><strong>Developer Tools</strong> (for bulk operations)</summary>

| Tool | Purpose | When to Use |
|------|---------|-------------|
| `search_canvas_tools` | Discover MCP tools and code API operations | Finding available tools and bulk ops |
| `execute_typescript` | Run TypeScript locally | 30+ items, custom logic, local per-item processing |

**Decision tree:** Simple query → MCP tools. Batch grading (10+) → `bulk_grade_submissions`. Complex bulk (30+) → `execute_typescript`.

</details>

### Quick Reference

**Course identifiers:** Canvas ID (`12345`), course code (`badm_350_120251_246794`), or SIS ID

**Cannot do:** Create/delete courses, modify course settings, access other users' data

**Rate limits:** ~700 requests/10 min. Use `max_concurrent=5` for bulk operations.

**Full documentation:** [AGENTS.md](AGENTS.md) | [tools/TOOL_MANIFEST.json](tools/TOOL_MANIFEST.json) | [tools/README.md](tools/README.md)

## Overview

The Canvas MCP Server bridges the gap between AI assistants and Canvas Learning Management System, providing role-specific workflows for students, educators, learning designers, and developers. Built on the Model Context Protocol (MCP), it is designed for MCP-compatible clients; setup and supported capabilities vary by client.

## Latest Release: v1.20.0

**Released:** December 2026 | **[Full Changelog](./CHANGELOG.md)** | **[All Releases](https://github.com/vishalsachdev/canvas-mcp/releases)**

This release adds the access notice at the top of this page and pauses live setup instructions. It does not grant or confirm permission to access Canvas.

- `bulk_grade_submissions` and `grade_with_rubric` read the current grade first and, by default, do not replace a grade a person entered ([#613](https://github.com/vishalsachdev/canvas-mcp/pull/613)). Exceptions: they still replace some scores that Canvas set itself, such as a missing-work zero, and the TypeScript grading functions do not have this check. See the [changelog](./CHANGELOG.md).
- New read tools: `list_planner_items`, and the optional `list_course_media` and `get_media_transcript`, which are off by default.
- Fixes to student grade and submission-status reporting.

## Previous Release: v1.19.0

Local servers default to read-only. This does not establish permission to access Canvas.

<details>
<summary>Previous releases</summary>

**v1.18.0** — One breaking change in the TypeScript sandbox: the network guard fails closed, so code run by `execute_typescript` is refused a connection to a host that is not on the sandbox allowlist ([#582](https://github.com/vishalsachdev/canvas-mcp/pull/582)). The guard is a JavaScript-level control, not a kernel-level one; see [#157](https://github.com/vishalsachdev/canvas-mcp/issues/157).

**v1.17.0** — Course names resolve in one call and an unmatched course identifier is refused ([#567](https://github.com/vishalsachdev/canvas-mcp/pull/567)); `create_rubric` no longer replaces an attached rubric; a hosted server with an empty Entra allowlist needs an explicit setting ([#563](https://github.com/vishalsachdev/canvas-mcp/pull/563)).

**v1.16.0** — A security release fixing three privately reported issues and the last gap in the 1.13.0 prompt-injection advisory, plus course group creation and opt-in submission text. Breaking for local code execution: the sandbox needs Node.js 22.18+.

**v1.15.0** — A hardening release: HTTP callers are kept apart from each other ([#480](https://github.com/vishalsachdev/canvas-mcp/pull/480), [#491](https://github.com/vishalsachdev/canvas-mcp/pull/491)), HTML is parsed in one bounded pass ([#515](https://github.com/vishalsachdev/canvas-mcp/pull/515)), the release pipeline verifies what it publishes, and `get_student_submission` is new ([#487](https://github.com/vishalsachdev/canvas-mcp/pull/487)).

**v1.14.0** — A student-tools and correctness release, most of it contributed by [@KKazuhaK](https://github.com/KKazuhaK). Read-only student tools for groups, grades and what-if scenarios, quizzes, calendar and a cross-course feed, plus Inbox messaging that is off unless the operator enables it ([#465](https://github.com/vishalsachdev/canvas-mcp/pull/465) to [#476](https://github.com/vishalsachdev/canvas-mcp/pull/476)). Guarded body edits with read-back confirmation ([#437](https://github.com/vishalsachdev/canvas-mcp/pull/437)), group and anonymous discussion reads ([#433](https://github.com/vishalsachdev/canvas-mcp/pull/433), [#439](https://github.com/vishalsachdev/canvas-mcp/pull/439); thanks [@papatistos](https://github.com/papatistos)), complete full-content reads ([#458](https://github.com/vishalsachdev/canvas-mcp/pull/458)) and shared course resolution ([#457](https://github.com/vishalsachdev/canvas-mcp/pull/457)). Behavior change: `assign_peer_review` never posts a placeholder submission ([#436](https://github.com/vishalsachdev/canvas-mcp/pull/436)). The suite runs on Windows in CI ([#456](https://github.com/vishalsachdev/canvas-mcp/pull/456)).

**v1.13.0** — A security release ([GHSA-hmr8-mvr2-mvw5](https://github.com/vishalsachdev/canvas-mcp/security/advisories/GHSA-hmr8-mvr2-mvw5)): tools that change anything exist only if the operator allows them. Breaking: HTTP servers are read-only unless `ALLOWED_WRITE_TOOLS` is set, `send_conversation` always previews first, `get_conversation_details` loses `auto_mark_read`, rubric grading stops when settings cannot be verified, and local file exports refuse HTTP callers. Also new: **`update_rubric`** for guarded edits of existing rubrics ([#386](https://github.com/vishalsachdev/canvas-mcp/pull/386)) and **`update_syllabus`**, which previews before replacing existing content. Fixed: external-tool assignments such as Gradescope are no longer reported missing ([#390](https://github.com/vishalsachdev/canvas-mcp/pull/390), thanks [@EastArctica](https://github.com/EastArctica)), TypeScript pagination follows `Link` headers within a page budget ([#403](https://github.com/vishalsachdev/canvas-mcp/pull/403)), and confirmation and grading workflows were hardened ([#394](https://github.com/vishalsachdev/canvas-mcp/pull/394) to [#408](https://github.com/vishalsachdev/canvas-mcp/pull/408)). The `execute_typescript` sandbox now runs as a non-root user with a read-only root filesystem ([#317](https://github.com/vishalsachdev/canvas-mcp/pull/317), [#339](https://github.com/vishalsachdev/canvas-mcp/pull/339)). Built on FastMCP 4 and MCP SDK 2 ([#354](https://github.com/vishalsachdev/canvas-mcp/pull/354)).

**v1.12.0** — A safety release: every delete tool asks first. Breaking: `delete_announcement` removed, `dry_run` removed from the announcement delete tools, `confirmation_token` required on all seven delete tools ([#318](https://github.com/vishalsachdev/canvas-mcp/issues/318)), and Python 3.10 dropped ([#315](https://github.com/vishalsachdev/canvas-mcp/issues/315)). Also new: `delete_assignment_with_confirmation`, `ACCESSIBILITY_CHECKERS` ([#325](https://github.com/vishalsachdev/canvas-mcp/issues/325)), and the content migration tools ([#309](https://github.com/vishalsachdev/canvas-mcp/issues/309)).

**v1.11.0** — A protocol-correctness release. Breaking: `send_peer_review_reminders` is now `send_peer_review_inbox_messages` ([#303](https://github.com/vishalsachdev/canvas-mcp/issues/303)); tool failures set MCP `isError: true` ([#270](https://github.com/vishalsachdev/canvas-mcp/issues/270)); string-returning tools no longer duplicate their payload into `structuredContent.result` ([#271](https://github.com/vishalsachdev/canvas-mcp/issues/271)); FastMCP floor 3.4.7 ([#293](https://github.com/vishalsachdev/canvas-mcp/issues/293)). Thanks [@jonespm](https://github.com/jonespm)

**v1.10.0** — A community bug-fix release driven by live reporter testing — thanks [@khagyard](https://github.com/khagyard), [@zqian](https://github.com/zqian), [@jonespm](https://github.com/jonespm), [@bruchris](https://github.com/bruchris), and [@SHIL0018](https://github.com/SHIL0018) (our second outside code contribution). Included a breaking `search_canvas_tools` response-shape change.

- **Breaking: `search_canvas_tools` response shape v2** ([#281](https://github.com/vishalsachdev/canvas-mcp/issues/281)). The tool now actually searches the ~99 registered MCP tools alongside the TypeScript code-API files (it previously searched only the latter, so "peer review" found nothing despite ~10 peer-review tools existing). Responses carry `schema_version: 2` with labeled `mcp_tools` / `code_execution_api` sections; the old flat `tools` key is gone. Full-detail code-API content is now also capped at 2,000 characters ([#287](https://github.com/vishalsachdev/canvas-mcp/issues/287))
- **Students can find their peer reviews** ([#275](https://github.com/vishalsachdev/canvas-mcp/issues/275)): `get_my_peer_reviews_todo` gained a direct per-assignment lookup and a Planner-feed discovery path — the same data source Canvas's own student UI uses — validated against a real production payload from the reporter
- **`create_announcement` fails safely on student tokens** ([#283](https://github.com/vishalsachdev/canvas-mcp/issues/283)): Canvas silently downgrades the create to a regular discussion topic; the tool now pre-checks course permissions and refuses before creating anything, auto-deletes the unintended topic if a downgrade still slips through, and steers AI clients away from posting the content via discussion tools as a fallback
- **Security:** stricter URL validation (code-scanning fix), Docker base bumped to `python:3.14-slim`, CI actions updated

**v1.9.0** — Prompt-injection hardening ([#239](https://github.com/vishalsachdev/canvas-mcp/issues/239)): Canvas-authored text arrives provenance-fenced as data-not-instructions; multi-recipient sends became two-step preview→confirm (breaking); write tools refuse fence markers; OSSF Scorecard published, CI actions SHA-pinned, `.mcpb` ships SLSA provenance; npm wizard retired ([#249](https://github.com/vishalsachdev/canvas-mcp/issues/249)). Eleven adversarial review rounds pre-merge

**v1.8.0** — Security-scan remediation: 11 of 12 findings fixed, three breaking (HTTPS-only Canvas URLs, stdio-only file transfer tools, no-overwrite downloads), a measured submissions authorization bypass closed centrally, CSV formula-injection protection, code execution fails closed, dependency floors raised (PR #251, #255)

**v1.7.0** — Correctness release from instructor bug reports: writes no longer report success when Canvas quietly did less than asked ([#219](https://github.com/vishalsachdev/canvas-mcp/issues/219)–[#221](https://github.com/vishalsachdev/canvas-mcp/issues/221)), Planner-API upcoming assignments ([#222](https://github.com/vishalsachdev/canvas-mcp/issues/222)), `check_enrollment` AMBIGUOUS answers ([#199](https://github.com/vishalsachdev/canvas-mcp/issues/199)), wire-format fixes for pages/inbox ([#207](https://github.com/vishalsachdev/canvas-mcp/issues/207), [#208](https://github.com/vishalsachdev/canvas-mcp/issues/208)), MCP-spec tool annotations ([#204](https://github.com/vishalsachdev/canvas-mcp/issues/204)), CSV rubric format fix ([#190](https://github.com/vishalsachdev/canvas-mcp/issues/190)), anonymization consolidated to the client layer ([#179](https://github.com/vishalsachdev/canvas-mcp/issues/179)). Thanks [@khagyard](https://github.com/khagyard) and [@zqian](https://github.com/zqian)

**v1.6.0** — Tier 1 student write tools behind an explicit allowlist ([#170](https://github.com/vishalsachdev/canvas-mcp/issues/170)), `get_my_enrollments` / `get_my_profile` ([#171](https://github.com/vishalsachdev/canvas-mcp/issues/171)), three-tier anonymization ([#166](https://github.com/vishalsachdev/canvas-mcp/issues/166), [#179](https://github.com/vishalsachdev/canvas-mcp/issues/179)), rubric association fixes ([#180](https://github.com/vishalsachdev/canvas-mcp/issues/180), [#181](https://github.com/vishalsachdev/canvas-mcp/issues/181)), `execute_typescript` became opt-in ([#178](https://github.com/vishalsachdev/canvas-mcp/issues/178)), ruff gating CI ([@w3lld1](https://github.com/w3lld1), PR #186)

**v1.5.0** — `get_syllabus` ([#134](https://github.com/vishalsachdev/canvas-mcp/issues/134)), `create_rubric_from_csv` ([#119](https://github.com/vishalsachdev/canvas-mcp/issues/119)), `update_discussion_topic` ([#154](https://github.com/vishalsachdev/canvas-mcp/issues/154)), fastmcp 2.x migration ([#145](https://github.com/vishalsachdev/canvas-mcp/issues/145)), dependency advisories cleared 33 → 0 with a gating CI scan (PR #156)

**v1.4.0** — `check_enrollment` (PR #126), Claude Desktop Extension `.mcpb`, Entra ID authenticated institutional hosting ([#115](https://github.com/vishalsachdev/canvas-mcp/issues/115), PR #125), HTTP fails closed without auth gate (PR #123)

**v1.3.0** — `create_rubric` (PR #100), `read_course_file` ([@DomBarker99](https://github.com/DomBarker99), PR #90), event-loop fix for user-scoped tools (PR #99), bulk-delete safety cap (PR #96), dependency pruning (PR #93)

**v1.2.0** — Role-Based Tool Filtering ([@Promithius-DR](https://github.com/Promithius-DR), PR #84), Accessibility Remediation (`fix_accessibility_issues`, scanner expanded 4→20 checks), Security Hardening (path traversal/symlink protections), Windows Support for `execute_typescript` (PR #85), CI consolidation (11→8 checks)

**v1.1.0** — Hosted Server (`mcp.illinihunt.org`), Learning Designer tools + 3 skills, Agent Skills on skills.sh, File Management ([@Metzpapa](https://github.com/Metzpapa), PR #75), Token Optimization, Generic Distribution

**v1.0.8** — Security Hardening (PII sanitization, audit logging, sandbox-by-default), Ruff linting, 235+ tests

**v1.0.7** — Assignment Update Tool (`update_assignment`), complete CRUD, 9 tests

**v1.0.6** — Module Management (7 tools), Page Settings (2 tools), 235+ tests

**v1.0.5** — Claude Code Skills, GitHub Pages site

**v1.0.4** — Code Execution API for token-efficient bulk operations, MCP 2.14 compliance

</details>

### For Students 👨‍🎓
Get AI-powered assistance with:
- Tracking upcoming assignments and deadlines
- Monitoring your grades across all courses
- Managing peer review assignments
- Accessing course content and discussions
- Organizing your TODO list

**[→ Student reference](https://canvas-mcp.illinihunt.org/student-guide.html)**

### For Educators 👨‍🏫
Enhance your teaching with:
- Assignment and grading management
- Student analytics and performance tracking
- Discussion and peer review facilitation
- Privacy controls designed to support FERPA-conscious workflows
- Bulk messaging and communication tools

**[→ Educator reference](https://canvas-mcp.illinihunt.org/educator-guide.html)**

### For Learning Designers 🎨
AI-powered course design and quality assurance:
- **Course scaffolding** — Build entire course structures from specs, templates, or by cloning existing courses
- **Quality audits** — Pre-semester QC checks for structure, content, publishing, and completeness
- **Accessibility review** — 20-check WCAG-oriented scanner (headings, tables, scope, contrast, alt text, links, captions, DesignPLUS migration), prioritized reports, guided remediation, and verification
- **Course structure analysis** — Full module→items tree in a single call for rapid course review

3 dedicated skills (`canvas-course-qc`, `canvas-accessibility-auditor`, `canvas-course-builder`) plus the `get_course_structure` tool.

## 🤖 Agent Skills

Pre-built workflow recipes that teach AI agents how to use Canvas MCP tools effectively. Available for **40+ coding agents** via [skills.sh](https://skills.sh), or as Claude Code-specific slash commands.

| Skill | For | What It Does |
|-------|-----|--------------|
| `canvas-week-plan` | Students | Weekly planner: due dates, submission status, grades, peer reviews |
| `canvas-morning-check` | Educators | Course health dashboard: submission rates, struggling students, deadlines |
| `canvas-bulk-grading` | Educators | Grading decision tree: single → bulk → code execution with safety checks |
| `canvas-peer-review-manager` | Educators | Full peer review pipeline: analytics, quality analysis, reminders, reports |
| `canvas-discussion-facilitator` | Both | Discussion browsing, participation monitoring, replying, facilitation |
| `canvas-course-qc` | Learning Designers | Pre-semester quality audit: structure, content, publishing, completeness |
| `canvas-accessibility-auditor` | Learning Designers | WCAG scan, prioritized report, guided remediation, verification |
| `canvas-course-builder` | Learning Designers | Scaffold courses from specs, templates, or existing courses |

## 🔒 Privacy & Data Protection

### For Educators: FERPA-Conscious Data Handling

Canvas MCP provides optional privacy controls that can support an institution's FERPA obligations. Compliance still depends on your deployment, configuration, institutional policy, and AI provider:

- **Response anonymization** converts supported identity fields to consistent anonymous IDs (Student_xxxxxxxx)
- **Email masking and supported PII-pattern filtering** in discussion posts and submissions
- **Local server deployment** with configurable privacy controls (`ENABLE_DATA_ANONYMIZATION=true`)
- **Privacy-conscious analytics**: Ask "Which students need support?" while reducing the identity data returned to the AI client
- **De-anonymization mapping tool** for faculty to correlate anonymous IDs with real students locally

When `ENABLE_DATA_ANONYMIZATION=true` is enabled, supported identity fields are anonymized before tool results reach the AI client. Review the [Educator Guide](https://canvas-mcp.illinihunt.org/educator-guide.html) and your institution's requirements before using student data.

### For Students: Data Scope & Privacy

- **Canvas-scoped access**: Student-specific tools use Canvas's "self" endpoints; shared course-content tools follow the permissions Canvas grants your account
- **No shared-server credential storage**: Local mode reads your Canvas token from your own `.env`. In authenticated institutional HTTP deployments, each request supplies the user's Canvas token and the server does not store it.
- **No built-in product analytics**: Canvas MCP does not add telemetry; Canvas and your AI client still apply their own logging and data policies
- **Optional anonymization**: Student tools are scoped to your own Canvas data, but your AI client's privacy policy still applies

## Hosted Server (Retired)

The public hosted server has been **retired**. For independent installations, review the [access and privacy guidance](https://canvas-mcp.illinihunt.org/policy.html).

The HTTP transport is a technical capability, not an authorization to deploy. The [Canvas OAuth documentation](https://developerdocs.instructure.com/services/canvas/oauth2/file.oauth) requires OAuth for multi-user applications.

## Available Tools

The Canvas MCP Server provides a set of tools for interacting with the Canvas LMS API. These tools are organized into logical categories for better discoverability and maintainability.

### Tool Categories

**Student Tools** (New!)
- Personal assignment tracking and deadline management
- Grade monitoring across all courses
- TODO list and peer review management
- Submission status tracking

**Shared Tools** (Both Students & Educators)
1. **Course Tools** - List and manage courses, get detailed information, generate summaries with syllabus content
2. **Discussion & Announcement Tools** - Manage discussions, announcements, and replies
3. **Page & Content Tools** - Access pages, modules, and course content

**Educator Tools**
4. **Assignment Tools** - Handle assignments, submissions, and peer reviews with analytics
5. **Rubric Tools** - Create, safely update, and list rubrics; associate them with assignments; and grade submissions (including `bulk_grade_submissions` for efficient batch grading). `update_rubric` is a guarded full replacement: it preserves existing criterion/rating IDs, requires a preview and confirmation, and verifies the result. See [rubric API behavior and grading caveats](docs/rubric-api-behavior.md).
6. **User & Enrollment Tools** - Manage enrollments, users, and groups
7. **Analytics Tools** - View student analytics, assignment statistics, and progress tracking
8. **Messaging Tools** - Send messages and announcements to students

**Developer Tools**
9. **Discovery Tools** - Search registered MCP tools and code execution API operations with `search_canvas_tools`; list code execution modules with `list_code_api_modules`
10. **Code Execution Tools** - Execute TypeScript code with `execute_typescript` so bulk item processing can stay out of the model's context

📖 [View Full Tool Documentation](tools/README.md) for detailed information about the available tools.

## Code Execution API

For bulk operations (30+ items), Canvas MCP supports **TypeScript code execution**. Process bulk operations locally without loading every item into the model’s context.

| Approach | Best For | Context Behavior |
|----------|----------|------------------|
| MCP tools | Simple queries, small datasets | Returns tool results to the model |
| `bulk_grade_submissions` | Batch grading 10-29 items | Handles a defined batch in one tool call |
| `execute_typescript` | 30+ items, custom logic | Processes items locally and returns selected output |

Use `search_canvas_tools` to discover available operations, then `execute_typescript` to run them locally. The default sandbox applies time, memory, environment, and best-effort network controls, but it is not a complete security boundary; use stronger external isolation when untrusted code or strict egress control is required (see [issue #157](https://github.com/vishalsachdev/canvas-mcp/issues/157)). Works on macOS, Linux, and Windows.

<details>
<summary>Code execution security details</summary>

### Security Modes

| Mode | Config | What It Does |
|------|--------|-------------|
| Local sandbox (default) | Node.js 22.18+ | Node permission model (reads only the code API; no file writes, child processes or native addons), timeout 120s, memory 512MB, filtered environment, best-effort network controls |
| Container sandbox | `TS_SANDBOX_MODE=container` | Container filesystem isolation via Docker/Podman; egress guarantees depend on deployment configuration |
| No sandbox | `ENABLE_TS_SANDBOX=false` | Full local access (not recommended) |

See [Bulk Grading Example](examples/bulk_grading_example.md) for a detailed walkthrough.

</details>

## Documentation

- **[Tool Documentation](tools/README.md)** — Reference for the available tools, including optional feature-gated tools
- **[Student Guide](https://canvas-mcp.illinihunt.org/student-guide.html)** — Student tool reference
- **[Educator Guide](https://canvas-mcp.illinihunt.org/educator-guide.html)** — FERPA considerations and educator workflows
- **[Bulk Grading Example](examples/bulk_grading_example.md)** — Batch grading walkthrough
- **[Development Guide](CLAUDE.md)** — Architecture and contributing

<details>
<summary>Technical details</summary>

Built on **FastMCP** with async `httpx`, `pydantic` validation, and `python-dotenv` configuration. Modern `src/` layout with `pyproject.toml`, type hints across core paths, connection pooling, pagination, and rate limiting. An automated test suite and `ruff` + `black` support code quality.

</details>

## Security

Runtime security and privacy controls:

| Layer | Default |
|-------|---------|
| PII sanitization in logs | `LOG_REDACT_PII=true` |
| Token validation on startup | Always on |
| Structured audit logging | Opt-in: `LOG_ACCESS_EVENTS=true` |
| Code execution guardrails | `ENABLE_TS_SANDBOX=true` (best-effort in local mode) |

Optional anonymization for FERPA-conscious educator workflows: `ENABLE_DATA_ANONYMIZATION=true`. See [Educator Guide](https://canvas-mcp.illinihunt.org/educator-guide.html) for scope and configuration details.

## Publishing

Published to [PyPI](https://pypi.org/project/canvas-mcp/), [MCP Registry](https://registry.modelcontextprotocol.io/), and [skills.sh](https://skills.sh) (agent skills). Releases are automated via GitHub Actions — tag a version (`git tag vX.Y.Z && git push origin vX.Y.Z`) and CI handles the rest.

## Contributing

Contributions are welcome! Feel free to:
- Submit issues for bugs or feature requests
- Create pull requests with improvements
- Share your use cases and feedback

## Contributors

Thanks to everyone who has contributed to Canvas MCP:

- **[@KKazuhaK](https://github.com/KKazuhaK)** — Student group, grade, quiz, calendar, feed and Inbox tools; Windows CI; course identifier resolver; complete full-content reads (#456 to #470)
- **[@bruchris](https://github.com/bruchris)** — UTF-8 on every text read and write in the test suite (#445)
- **[@papatistos](https://github.com/papatistos)** — Group-space discussions and anonymous discussion reads via GraphQL (#433, #439)
- **[@lindsay-cheng](https://github.com/lindsay-cheng)** — Canvas `missing` flag for overdue submissions (#423)
- **[@EastArctica](https://github.com/EastArctica)** — External-tool assignments no longer reported missing (#390)
- **[@DomBarker99](https://github.com/DomBarker99)** — `read_course_file` tool for remote MCP deployments (#90)
- **[@Promithius-DR](https://github.com/Promithius-DR)** — Role-based tool filtering and tool annotations (#84)
- **[@Metzpapa](https://github.com/Metzpapa)** — File download and listing tools (#75)
- **[@JCSnap](https://github.com/JCSnap)** — Student tool bug fixes (#72, #73)

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

Created by [Vishal Sachdev](https://github.com/vishalsachdev)
