<p align="center">
  <img src="docs/canvas-mcp-header.png" alt="Canvas MCP — AI tools for Canvas LMS" width="800">
</p>

# Canvas MCP Server

<!--mcp-name: io.github.vishalsachdev/canvas-mcp-->

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT) [![skills.sh](https://img.shields.io/badge/skills.sh-canvas--mcp-blue)](https://skills.sh)

MCP server for Canvas LMS with **up to 131 tools** and **8 agent skills**. Designed for Claude Desktop, Cursor, Codex, Windsurf, and [40+ other agents](https://skills.sh); setup and capabilities vary by client.

## Quick Start

> [!IMPORTANT]
> **Breaking change for local users in v1.19.0.** Builds containing PR #599 start
> in read-only mode unless you enable specific write tools. If you use Canvas MCP
> to edit, publish, grade, or message, see [Enable specific write tools](#enable-specific-write-tools)
> before upgrading. The v1.18.0 Claude Desktop bundle predates the new setting.

### Faculty quick start

**Claude Desktop:** download `canvas-mcp.mcpb` from the [latest release](https://github.com/vishalsachdev/canvas-mcp/releases/latest) and double-click it. It prompts for your Canvas URL and token. The URL must include `/api/v1`. No terminal needed. [Details and Windows notes](#install-as-a-claude-desktop-extension-easiest).

**Cursor, Claude Code, and other clients:** install [uv](https://docs.astral.sh/uv/getting-started/installation/), then add this to the client config. Put your token and Canvas URL in the client's `env` block. A `.env` file in the current directory is not loaded for this path.

```json
{
  "mcpServers": {
    "canvas-api": {
      "command": "uvx",
      "args": ["--from", "canvas-mcp", "canvas-mcp-server"],
      "env": {
        "CANVAS_API_TOKEN": "your_token",
        "CANVAS_API_URL": "https://your-institution.instructure.com/api/v1"
      }
    }
  }
}
```

Cursor reads `~/.cursor/mcp.json` on macOS and Linux, and `%USERPROFILE%\.cursor\mcp.json` on Windows. A project file at `.cursor/mcp.json` also works.

The one-liner `uvx --from canvas-mcp canvas-mcp-server` works with the published PyPI package. After a release that includes the `canvas-mcp` console script, `uvx canvas-mcp` is an equivalent short form.

Get a Canvas API token from **Canvas → Account → Settings → New Access Token**. Some institutions issue tokens by request form instead. Illinois steps are under [Configure Environment](#2-configure-environment).

**Verify:** after you have a token, `uvx --from canvas-mcp canvas-mcp-server --test` should report a successful Canvas connection. Then restart your client.

**Optional: add the workflow skills.** These teach your agent the multi-step recipes (weekly plan, morning check, bulk grading, peer review, course QC) on top of the tools:

```bash
npx skills add vishalsachdev/canvas-mcp
```

See [Agent Skills](#-agent-skills) for the list. If your agent is Claude Code, the same recipes are also available as slash commands.

For a source install (`git clone` and a virtualenv), see [Local Installation](#local-installation).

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

## Latest Release: v1.19.0

Local Canvas MCP servers default to read-only. To continue editing, publishing,
grading, or messaging, [enable the specific tools you use](#enable-specific-write-tools).

[Full Changelog](./CHANGELOG.md) | [All Releases](https://github.com/vishalsachdev/canvas-mcp/releases)

## Previous Release: v1.18.0

**Released:** November 2026 | **[Full Changelog](./CHANGELOG.md)** | **[All Releases](https://github.com/vishalsachdev/canvas-mcp/releases)**

A minor release with one breaking change, in the TypeScript sandbox (local and container mode).

- **Breaking: the sandbox network guard fails closed** ([#582](https://github.com/vishalsachdev/canvas-mcp/pull/582)). Code run by `execute_typescript` can connect only to a host on the sandbox allowlist. A connection with no host, a local socket path or UDP is refused with `SANDBOX_NETWORK_BLOCKED`.
- The check runs at the socket level, so `net`, `tls`, `http`, `https`, `http2` and `fetch` all go through it, and every worker thread loads the guard.
- The guard remains a JavaScript-level control. Kernel-level egress is tracked in [#157](https://github.com/vishalsachdev/canvas-mcp/issues/157).

<details>
<summary>Previous releases</summary>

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

**[→ Get Started as a Student](https://canvas-mcp.illinihunt.org/student-guide.html)**

### For Educators 👨‍🏫
Enhance your teaching with:
- Assignment and grading management
- Student analytics and performance tracking
- Discussion and peer review facilitation
- Privacy controls designed to support FERPA-conscious workflows
- Bulk messaging and communication tools

**[→ Get Started as an Educator](https://canvas-mcp.illinihunt.org/educator-guide.html)**

### For Learning Designers 🎨
AI-powered course design and quality assurance:
- **Course scaffolding** — Build entire course structures from specs, templates, or by cloning existing courses
- **Quality audits** — Pre-semester QC checks for structure, content, publishing, and completeness
- **Accessibility review** — 20-check WCAG-oriented scanner (headings, tables, scope, contrast, alt text, links, captions, DesignPLUS migration), prioritized reports, guided remediation, and verification
- **Course structure analysis** — Full module→items tree in a single call for rapid course review

3 dedicated skills (`canvas-course-qc`, `canvas-accessibility-auditor`, `canvas-course-builder`) plus the `get_course_structure` tool.

## 🤖 Agent Skills

Pre-built workflow recipes that teach AI agents how to use Canvas MCP tools effectively. Available for **40+ coding agents** via [skills.sh](https://skills.sh), or as Claude Code-specific slash commands.

### Install via skills.sh (Any Agent)

Skills call the MCP tools, so [install the server](#quick-start) first; a skill without the server has nothing to run.

```bash
npx skills add vishalsachdev/canvas-mcp
```

This launches an interactive picker to install skills into your agent of choice (Claude Code, Cursor, Codex, OpenCode, Cline, Zed, and [many more](https://skills.sh)).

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

Install a specific skill:

```bash
npx skills add vishalsachdev/canvas-mcp -s canvas-week-plan
```

### Claude Code Slash Commands

If you use [Claude Code](https://claude.ai/code), the same workflows are also available as slash commands:

```
You: /canvas-morning-check CS 101
Claude: [Generates comprehensive course status report]

You: /canvas-week-plan
Claude: [Shows prioritized weekly assignment plan]
```

Claude Code skills are located in `.claude/skills/` and can be customized for your workflow.

**Want a custom skill?** [Submit a request](https://github.com/vishalsachdev/canvas-mcp/issues/new?labels=skill-request&title=[Skill%20Request]) describing your repetitive workflow!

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

The public hosted server (`mcp.illinihunt.org`) has been **retired**. A public MCP endpoint without an access gate isn't safe to operate — it would expose the built-in code-execution tool — so the supported path is **[local installation](#local-installation)** below.

The HTTP/streamable transport itself remains fully supported for **self-hosting behind your own authentication** (`canvas-mcp-server --transport streamable-http`). Running a shared, authenticated instance for your institution? See **[deploy/azure/](deploy/azure/)** for a production-tested deployment specification (Azure App Service + Entra ID platform auth, per-user Canvas tokens) with sample workflow and config templates. For a small team that wants a shared HTTP instance without running a container platform, see **[deploy/floo/](deploy/floo/)** (Floo hosting, per-person access keys, per-user Canvas tokens).

---

## Prerequisites (Local Installation)

- **Python 3.11+** - Required for modern features and type hints
- **Canvas API Access** - API token and institution URL
- **MCP Client** - An MCP-compatible client (Claude Desktop, Cursor, Zed, Windsurf, Continue, etc.); setup and capabilities vary by client

### Supported MCP Clients

Canvas MCP is designed for MCP-compatible clients, including [Claude Desktop](https://claude.ai/download), [Codex](https://developers.openai.com/codex), [Cursor](https://cursor.sh), [Zed](https://zed.dev), [Windsurf](https://codeium.com/windsurf), [Continue](https://continue.dev), [Replit](https://replit.com), and [Copilot Studio](https://www.microsoft.com/microsoft-copilot/microsoft-copilot-studio). Setup details and supported capabilities vary by client.

Canvas MCP uses documented Canvas API patterns such as a User-Agent header and `per_page` pagination. It is intended for Canvas Cloud and compatible self-hosted instances.

## Install as a Claude Desktop Extension (easiest)

If you use **Claude Desktop**, you can install Canvas MCP with one click — no terminal, no config-file editing:

1. Download `canvas-mcp.mcpb` from the [latest release](https://github.com/vishalsachdev/canvas-mcp/releases/latest).
2. Double-click the file (or drag it into Claude Desktop → Settings → Extensions).
3. When prompted, enter your **Canvas API URL** — this must include the `/api/v1` path (e.g. `https://canvas.youruniversity.edu/api/v1`) — and your **Canvas API token** (Canvas → Account → Settings → New Access Token — some institutions issue these by request form instead, see [below](#2-configure-environment)). The token is stored in your OS keychain.

The extension runs the server locally and calls Canvas with **your own** token, so requests use that token's Canvas permissions. Canvas and your AI client may retain their own activity records. The extension uses `uv` to select Python 3.13 and manage dependencies; `uv` downloads Python 3.13 on first launch if it is missing (internet access is required, and Python downloads must be allowed). You do not need to install Python separately or change your system's default Python. For other clients, or to run from source, use the manual setup below.

**Windows troubleshooting:** `spawn uv ENOENT` means Claude Desktop cannot find `uv`. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then fully quit and reopen Claude Desktop so it picks up the updated PATH. Older extension bundles can select Python 3.15 and fail while compiling `cffi` with a "Microsoft Visual C++ 14.0 or greater is required" error; explicitly select Python 3.13 with `uv run --python 3.13` in a manual client configuration instead of installing a compiler. See [issue #391](https://github.com/vishalsachdev/canvas-mcp/issues/391). Existing released bundles do not acquire launcher changes until you install a release containing them.

## Enable specific write tools

If you only look up Canvas information or draft changes for review, keep the
read-only default. If you want to edit existing Canvas pages, enable
`edit_page_content`. Publishing an existing page also needs
`update_page_settings`. Adding an assignment, entering grades, and sending
messages each require their own tool permission. See the [tool reference](tools/README.md)
for exact names.

- **Claude Desktop extension:** In a bundle containing PR #599, open the Canvas
  MCP extension settings and enter `edit_page_content` in **Allowed write tools**.
  The default is `none`. Use commas to separate names if you need multiple tools.
- **Codex, Claude Code, Cursor, and other local clients:** Set
  `ALLOWED_WRITE_TOOLS=edit_page_content` in the environment of the Canvas MCP
  server entry or in the server's `.env`. Configure each server process that
  needs write access. For Codex, add the following to the existing server
  configuration, using your server entry's name.

  ```toml
  [mcp_servers.canvas-api.env]
  ALLOWED_WRITE_TOOLS = "edit_page_content"
  ```

- **Shared HTTP or Azure:** The server operator sets the allowlist on the hosted
  server. HTTP already defaults to read-only.

Restart the server or client, then check the client's MCP tool list for the
expected tool. An unknown name stops the server at startup. The allowlist grants
access to whole tools, and Canvas applies the permissions of the caller's token.

## Local Installation

### Install from PyPI with uvx

If you already have [uv](https://docs.astral.sh/uv/getting-started/installation/), you do not need to clone the repo:

```bash
uvx --from canvas-mcp canvas-mcp-server --help
```

Put `CANVAS_API_TOKEN` and `CANVAS_API_URL` in your MCP client's `env` block, as shown in the [Faculty quick start](#faculty-quick-start). Do not rely on a `.env` file for this path. A PyPI or `uvx` install does not load `.env` from the current directory.

The rest of this section is the source install (`git clone`, virtualenv, and a `.env` file).

### 1. Install Dependencies

```bash
# (Recommended) Use a dedicated virtualenv so the MCP binary is in a stable location
python3 -m venv .venv
. .venv/bin/activate

# Install the package editable
pip install -e .
```

### 2. Configure Environment

```bash
# Copy environment template
cp env.template .env

# Edit with your Canvas credentials
# Required: CANVAS_API_TOKEN, CANVAS_API_URL
```

Get your Canvas API token from: **Canvas → Account → Settings → New Access Token**

> **Some institutions gate token creation.** Where self-service is disabled, the
> "New Access Token" button is missing or errors out, and tokens are issued through an
> IT request form instead. Check your institution's IT knowledge base before concluding
> that API access is unavailable to you.
>
> **University of Illinois Urbana-Champaign** works this way for *everyone* — students
> and instructors alike. Request a token with the
> [Canvas API Token Request form](https://help.uillinois.edu/TDClient/42/UIUC/Requests/TicketRequests/NewForm?ID=4AZBjiZfXWs_&RequestorType=Service)
> (NetID login required). Once it is approved:
>
> 1. Go to **Canvas → Account → Settings → Approved Integrations**, find the new token,
>    click **Activate**, and refresh the page.
> 2. Retrieve the token value from the U of I Box link Technology Services sends you.
>
> As of August 2026, all new Illinois tokens carry a **30-day expiration** (an upstream
> Instructure requirement). Expiry is not monitored or announced, and expired tokens are
> removed without notice — request the replacement before the current one lapses.
> Full details: [Answers KB 150325](https://answers.uillinois.edu/illinois/internal/150325).
>
> **Students elsewhere**: if you see "There is a limit to the number of access tokens you
> can create" or cannot find the token creation option, contact your institution's Canvas
> administrator or IT support department to request API access.

### 3. MCP Client Configuration

Canvas MCP is designed for MCP-compatible clients. Below are configuration examples for popular clients; exact setup and capabilities vary by client:

<details open>
<summary><strong>Claude Desktop</strong> (Most Popular)</summary>

**Configuration file location:**
- **macOS**: `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows**: `%APPDATA%\Claude\claude_desktop_config.json`

**Recommended (uvx, no clone):**
```json
{
  "mcpServers": {
    "canvas-api": {
      "command": "uvx",
      "args": ["--from", "canvas-mcp", "canvas-mcp-server"],
      "env": {
        "CANVAS_API_TOKEN": "your_token",
        "CANVAS_API_URL": "https://your-institution.instructure.com/api/v1"
      }
    }
  }
}
```

**From a local clone:**
```json
{
  "mcpServers": {
    "canvas-api": {
      "command": "/absolute/path/to/canvas-mcp/.venv/bin/canvas-mcp-server"
    }
  }
}
```

**Note**: For the clone path, use the absolute path to your virtualenv binary to avoid issues with shell-specific PATH entries (e.g., pyenv shims). A `.env` file at the repo root is loaded for that path. For `uvx`, put credentials in the `env` block instead.

</details>

<details>
<summary><strong>Codex</strong></summary>

Codex can launch the server as a local stdio MCP server. Add this entry to `~/.codex/config.toml`, replacing the example paths with absolute paths on your machine:

```toml
[mcp_servers.canvas-api]
command = "/absolute/path/to/canvas-mcp/.venv/bin/canvas-mcp-server"
cwd = "/absolute/path/to/canvas-mcp"
```

Setting `cwd` to the repository lets the server find the `.env` file created above even when you start Codex elsewhere. Alternatively, register the command with the Codex CLI:

```bash
codex mcp add canvas-api -- /absolute/path/to/canvas-mcp/.venv/bin/canvas-mcp-server
```

The CLI command does not set a persistent working directory. After running it, add the `cwd` line to the existing `[mcp_servers.canvas-api]` table in `~/.codex/config.toml`; do not create a second table with the same name.

Run `codex mcp list` to verify the registration, then restart Codex. In the Codex TUI, `/mcp` shows the active server and its tools.

</details>

<details>
<summary><strong>Cursor</strong></summary>

**Configuration file location:**
- **macOS/Linux**: `~/.cursor/mcp.json` (global) or `.cursor/mcp.json` (project)
- **Windows**: `%USERPROFILE%\.cursor\mcp.json`

**Recommended (uvx, no clone):**
```json
{
  "mcpServers": {
    "canvas-api": {
      "command": "uvx",
      "args": ["--from", "canvas-mcp", "canvas-mcp-server"],
      "env": {
        "CANVAS_API_TOKEN": "your_token",
        "CANVAS_API_URL": "https://your-institution.instructure.com/api/v1"
      }
    }
  }
}
```

**From a local clone:**
```json
{
  "mcpServers": {
    "canvas-api": {
      "command": "/absolute/path/to/canvas-mcp/.venv/bin/canvas-mcp-server"
    }
  }
}
```

</details>

<details>
<summary><strong>Zed</strong></summary>

**Configuration:** Add to Zed's `settings.json` (accessible via Settings menu)

```json
{
  "context_servers": {
    "canvas-api": {
      "command": {
        "path": "/absolute/path/to/canvas-mcp/.venv/bin/canvas-mcp-server",
        "args": []
      }
    }
  }
}
```

</details>

<details>
<summary><strong>Windsurf IDE</strong></summary>

**Configuration file location:**
- **macOS**: `~/Library/Application Support/Windsurf/mcp_config.json`
- **Windows**: `%APPDATA%\Windsurf\mcp_config.json`

**Configuration:**
```json
{
  "mcpServers": {
    "canvas-api": {
      "command": "/absolute/path/to/canvas-mcp/.venv/bin/canvas-mcp-server"
    }
  }
}
```

</details>

<details>
<summary><strong>Continue</strong></summary>

**Configuration:** Add to Continue's `config.json` (accessible via Continue settings)

```json
{
  "mcpServers": {
    "canvas-api": {
      "command": "/absolute/path/to/canvas-mcp/.venv/bin/canvas-mcp-server"
    }
  }
}
```

</details>

<details>
<summary><strong>Other MCP Clients</strong></summary>

For other MCP-compatible clients, the general pattern is:

1. Locate your client's MCP configuration file
2. Add a server entry with:
   - **Server name**: `canvas-api` (or any name you prefer)
   - **Command**: Full path to `canvas-mcp-server` binary
   - **Optional args**: Additional arguments if needed

Consult your client's MCP documentation for specific configuration format and file locations.

</details>

> **Windows users**: Replace forward slashes with backslashes in paths (e.g., `C:\Users\YourName\canvas-mcp\.venv\Scripts\canvas-mcp-server.exe`)

## Verification

Test your setup:

```bash
# Test Canvas API connection
canvas-mcp-server --test

# View configuration
canvas-mcp-server --config

# Start server (for manual testing)
canvas-mcp-server
```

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
<summary>Code execution examples and security details</summary>

### Bulk Grading Example

```typescript
import { bulkGrade } from './canvas/grading/bulkGrade';

await bulkGrade({
  courseIdentifier: "60366",
  assignmentId: "123",
  gradingFunction: (submission) => {
    const notebook = submission.attachments?.find(f =>
      f.filename.endsWith('.ipynb')
    );
    if (!notebook) return null;
    return { points: 100, comment: "Great work!" };
  }
});
```

### Security Modes

| Mode | Config | What It Does |
|------|--------|-------------|
| Local sandbox (default) | Node.js 22.18+ | Node permission model (reads only the code API; no file writes, child processes or native addons), timeout 120s, memory 512MB, filtered environment, best-effort network controls |
| Container sandbox | `TS_SANDBOX_MODE=container` | Container filesystem isolation via Docker/Podman; egress guarantees depend on deployment configuration |
| No sandbox | `ENABLE_TS_SANDBOX=false` | Full local access (not recommended) |

See [Bulk Grading Example](examples/bulk_grading_example.md) for a detailed walkthrough.

</details>

## Usage

MCP clients start the server automatically. Just ask naturally:

- *"What's due this week?"* / *"Show my grades"* / *"What peer reviews do I need?"*
- *"Who hasn't submitted Assignment 3?"* / *"Send reminders to missing students"*

Quick start guides: [Student](examples/student_quickstart.md) | [Educator](examples/educator_quickstart.md) | [Real-World Workflows](examples/real_world_workflows.md) | [Troubleshooting](examples/common_issues.md)

## Documentation

- **[Tool Documentation](tools/README.md)** — Reference for the available tools, including optional feature-gated tools
- **[Student Guide](https://canvas-mcp.illinihunt.org/student-guide.html)** — Getting started as a student
- **[Educator Guide](https://canvas-mcp.illinihunt.org/educator-guide.html)** — FERPA considerations and educator workflows
- **[Bulk Grading Example](examples/bulk_grading_example.md)** — Batch grading walkthrough
- **[Development Guide](CLAUDE.md)** — Architecture and contributing

<details>
<summary>Technical details</summary>

Built on **FastMCP** with async `httpx`, `pydantic` validation, and `python-dotenv` configuration. Modern `src/` layout with `pyproject.toml`, type hints across core paths, connection pooling, pagination, and rate limiting. An automated test suite and `ruff` + `black` support code quality.

</details>

## Troubleshooting

If you encounter issues:

1. **Server Won't Start** - Verify your [Local Installation](#local-installation) setup: `.env` file, virtual environment path, and dependencies
2. **Authentication Errors** - Check your Canvas API token validity and permissions
3. **Connection Issues** - Verify Canvas API URL correctness and network access
4. **Debugging** - Check your MCP client's console logs (e.g., Claude Desktop's developer console) or run server manually for error output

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

## Related project: UIUC Course MCP

From Canvas MCP creator [Vishal Sachdev](https://github.com/vishalsachdev), [UIUC Course MCP](https://vishalsachdev.github.io/uiuc-course-mcp/) brings public Illinois course search, descriptions and section schedules into your local AI assistant. It is read-only and requires no account or API key. Use it for course discovery, and Canvas MCP for supported workflows inside your Canvas courses. The servers have separate setups; no automatic account linking is built in.

[Get started](https://vishalsachdev.github.io/uiuc-course-mcp/#setup) · [Source and feature requests](https://github.com/vishalsachdev/uiuc-course-mcp)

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
