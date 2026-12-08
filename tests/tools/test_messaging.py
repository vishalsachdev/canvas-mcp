"""
Tests for messaging-related MCP tools.
"""

from unittest.mock import AsyncMock, patch

import pytest


def get_tool_function(tool_name: str):
    """Get a tool function by name by capturing it during registration."""
    from fastmcp import FastMCP

    from canvas_mcp.tools.messaging import register_shared_messaging_tools

    mcp = FastMCP("test")
    captured_functions = {}

    original_tool = mcp.tool
    def capturing_tool(*args, **kwargs):
        decorator = original_tool(*args, **kwargs)
        def wrapper(fn):
            captured_functions[fn.__name__] = fn
            return decorator(fn)
        return wrapper

    mcp.tool = capturing_tool
    register_shared_messaging_tools(mcp)

    return captured_functions.get(tool_name)


def get_educator_tool_function(tool_name: str):
    """Get an educator messaging tool function by name."""
    from fastmcp import FastMCP

    from canvas_mcp.tools.messaging import register_educator_messaging_tools

    mcp = FastMCP("test")
    captured_functions = {}

    original_tool = mcp.tool

    def capturing_tool(*args, **kwargs):
        decorator = original_tool(*args, **kwargs)

        def wrapper(fn):
            captured_functions[fn.__name__] = fn
            return decorator(fn)

        return wrapper

    mcp.tool = capturing_tool
    register_educator_messaging_tools(mcp)

    return captured_functions.get(tool_name)


class TestMarkConversationsRead:
    """Tests for the mark_conversations_read tool."""

    @pytest.mark.asyncio
    async def test_sends_form_data(self):
        """Regression for #208: /conversations batch update requires form data.

        Sent as JSON, the literal key "conversation_ids[]" is not recognized
        by Canvas (bracket syntax only means an array in form encoding), so
        the update fails. The request must use use_form_data=True like every
        other /conversations write in this repo.
        """
        with patch('canvas_mcp.tools.messaging.make_canvas_request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = [{"id": 319, "workflow_state": "read"}]

            mark_conversations_read = get_tool_function("mark_conversations_read")
            result = await mark_conversations_read(conversation_ids=["319"])

            assert result.get("success") is True
            call = mock_request.call_args
            assert call.kwargs.get("use_form_data") is True
            assert call.kwargs.get("data") == {
                "conversation_ids[]": ["319"],
                "event": "mark_as_read",
            }

    @pytest.mark.asyncio
    async def test_empty_ids_rejected(self):
        """Empty conversation_ids returns an error without calling Canvas."""
        with patch('canvas_mcp.tools.messaging.make_canvas_request', new_callable=AsyncMock) as mock_request:
            mark_conversations_read = get_tool_function("mark_conversations_read")
            result = await mark_conversations_read(conversation_ids=[])

            assert "error" in result
            mock_request.assert_not_called()


class TestMessagingTools:
    """Test messaging tool functions."""

    @pytest.mark.asyncio
    async def test_peer_review_message_tool_names_canvas_inbox_delivery(self):
        """A direct Inbox message must not masquerade as Canvas's native reminder."""
        from fastmcp import FastMCP

        from canvas_mcp.tools.messaging import register_educator_messaging_tools

        mcp = FastMCP("test")
        register_educator_messaging_tools(mcp)
        tools = {tool.name: tool for tool in await mcp.list_tools()}

        assert "send_peer_review_inbox_messages" in tools
        assert "send_peer_review_reminders" not in tools
        assert "Canvas Inbox" in (
            tools["send_peer_review_inbox_messages"].description or ""
        )

    @pytest.mark.asyncio
    async def test_peer_review_inbox_messages_refuse_without_grade_permission(self):
        """A student token must be refused before any message can be prepared."""
        requests = []

        async def fake_canvas_request(method, endpoint, **kwargs):
            requests.append((method, endpoint, kwargs))
            if endpoint == "/courses/60366/permissions":
                return {"manage_grades": False}
            return {"name": "Essay 1", "html_url": "https://canvas/e1"}

        with patch(
            "canvas_mcp.core.cache.resolve_numeric_course_id",
            new=AsyncMock(return_value=("60366", None)),
        ), patch(
            "canvas_mcp.tools.messaging.make_canvas_request",
            new=fake_canvas_request,
        ):
            tool = get_educator_tool_function("send_peer_review_inbox_messages")
            result = await tool("badm_350_120251", 42, ["101"])

        assert result["nothing_sent"] is True
        assert "manage grades" in result["error"].lower()
        assert requests == [
            (
                "get",
                "/courses/60366/permissions",
                {"params": {"permissions[]": "manage_grades"}},
            )
        ]

    @pytest.mark.asyncio
    async def test_peer_review_inbox_messages_preview_then_send_with_resolved_course(self):
        """A permitted educator sees an Inbox preview before the resolved send."""
        requests = []

        async def fake_canvas_request(method, endpoint, **kwargs):
            requests.append((method, endpoint, kwargs))
            if endpoint == "/courses/60366/permissions":
                return {"manage_grades": True}
            if endpoint == "/courses/60366/assignments/42":
                return {"name": "Essay 1", "html_url": "https://canvas/e1"}
            if method == "post" and endpoint == "/conversations":
                return {"id": 9}
            return {"error": f"Unexpected request: {method} {endpoint}"}

        with patch(
            "canvas_mcp.core.cache.resolve_numeric_course_id",
            new=AsyncMock(return_value=("60366", None)),
        ), patch(
            "canvas_mcp.tools.messaging.make_canvas_request",
            new=fake_canvas_request,
        ):
            tool = get_educator_tool_function("send_peer_review_inbox_messages")
            preview = await tool("badm_350_120251", 42, ["101", "102"])
            result = await tool(
                "badm_350_120251",
                42,
                ["101", "102"],
                confirmation_token=preview["confirmation_token"],
            )

        assert preview["preview"] is True
        assert preview["nothing_sent"] is True
        assert preview["delivery"] == "Direct Canvas Inbox messages"
        assert result["success"] is True
        post = next(request for request in requests if request[0] == "post")
        assert post[1] == "/conversations"
        assert post[2]["data"]["context_code"] == "course_60366"

    @pytest.mark.asyncio
    async def test_peer_review_inbox_messages_fail_closed_when_permission_is_unknown(self):
        """A failed permission check must not be misreported as a student role."""

        async def fake_canvas_request(method, endpoint, **kwargs):
            return {"error": "HTTP error: 503, Details: unavailable"}

        with patch(
            "canvas_mcp.core.cache.resolve_numeric_course_id",
            new=AsyncMock(return_value=("60366", None)),
        ), patch(
            "canvas_mcp.tools.messaging.make_canvas_request",
            new=fake_canvas_request,
        ):
            tool = get_educator_tool_function("send_peer_review_inbox_messages")
            result = await tool("badm_350_120251", 42, ["101"])

        assert result["nothing_sent"] is True
        assert "could not verify" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_peer_review_inbox_messages_report_preflight_failure_as_unsent(self):
        """Unexpected preflight failures must still make the no-send result explicit."""
        with patch(
            "canvas_mcp.core.cache.resolve_numeric_course_id",
            new=AsyncMock(side_effect=RuntimeError("cache unavailable")),
        ):
            tool = get_educator_tool_function("send_peer_review_inbox_messages")
            result = await tool("badm_350_120251", 42, ["101"])

        assert result["nothing_sent"] is True
        assert "Canvas Inbox" in result["error"]

    @pytest.mark.asyncio
    async def test_send_conversation(self):
        """Test sending a conversation/message."""
        message_data = {
            "recipients": ["1001", "1002"],
            "subject": "Test Message",
            "body": "This is a test message"
        }

        with patch('canvas_mcp.core.client.make_canvas_request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = {"id": 201, "subject": "Test Message"}

            from canvas_mcp.core.client import make_canvas_request

            result = await make_canvas_request("post", "/conversations", data=message_data)

            assert result["subject"] == "Test Message"

    @pytest.mark.asyncio
    async def test_message_validation(self):
        """Test message validation."""
        # Test empty recipients
        recipients = []
        assert len(recipients) == 0

        # Test valid recipients
        recipients = ["1001"]
        assert len(recipients) > 0

    @pytest.mark.asyncio
    async def test_conversation_error_handling(self):
        """Test error handling in conversation sending."""
        with patch('canvas_mcp.core.client.make_canvas_request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = {"error": "Invalid recipients"}

            from canvas_mcp.core.client import make_canvas_request

            result = await make_canvas_request("post", "/conversations", data={})

            assert "error" in result


    @pytest.mark.asyncio
    @pytest.mark.parametrize("identifier", ["badm_350_120251", "60366", "sis_course_id:BADM350"])
    async def test_peer_review_followup_campaign_uses_resolved_course(self, identifier):
        """Preview and both confirmed batches must target the resolved course."""
        requests = []

        async def fake_canvas_request(method, endpoint, **kwargs):
            requests.append((method, endpoint, kwargs))
            if method == "post":
                return [{"id": len(requests)}]
            return {"name": "Essay 1", "html_url": "https://canvas/e1"}

        analytics = {
            "completion_groups": {
                "none_complete": [{"student_id": "101", "student_name": "A"}],
                "partial_complete": [{"student_id": "102", "student_name": "B"}],
                "complete": [],
            }
        }

        with patch(
            "canvas_mcp.core.cache.is_http_request_active", return_value=True,
        ), patch(
            "canvas_mcp.core.cache.fetch_all_paginated_results",
            new=AsyncMock(return_value=[{
                "id": 60366, "course_code": "badm_350_120251",
                "name": "Business Analytics", "sis_course_id": "BADM350",
            }]),
        ), patch(
            "canvas_mcp.core.peer_reviews.PeerReviewAnalyzer.get_completion_analytics",
            new=AsyncMock(return_value=analytics),
        ) as analyze, patch(
            "canvas_mcp.tools.messaging.make_canvas_request",
            new=fake_canvas_request,
        ):
            tool = get_educator_tool_function("send_peer_review_followup_campaign")
            preview = await tool(identifier, 42)
            assert analyze.await_args.kwargs["course_id"] == "60366"
            assert preview["preview"] is True
            assert preview["nothing_sent"] is True
            assert [(method, endpoint) for method, endpoint, _ in requests] == [
                ("get", "/courses/60366/assignments/42"),
                ("get", "/courses/60366/assignments/42"),
            ]
            token = preview["confirmation_token"]
            result = await tool(identifier, 42, confirmation_token=token)
            replay = await tool(identifier, 42, confirmation_token=token)

        assert result["success"] is True
        assert result["summary"]["total_reminders_sent"] == 2
        assert "already used" in replay["error"]
        posts = [(endpoint, kwargs) for method, endpoint, kwargs in requests if method == "post"]
        assert len(posts) == 2
        assert [kwargs["data"]["recipients[]"] for _, kwargs in posts] == [["101"], ["102"]]
        for endpoint, kwargs in posts:
            assert endpoint == "/conversations"
            assert kwargs["data"]["context_code"] == "course_60366"
            assert kwargs["use_form_data"] is True

    @pytest.mark.asyncio
    async def test_peer_review_campaign_rejects_changed_resolved_course(self):
        """Even unchanged messages and recipients cannot authorize another course."""
        requests = []

        async def fake_canvas_request(method, endpoint, **kwargs):
            requests.append((method, endpoint))
            return {"name": "Essay 1", "html_url": ""}

        analytics = {"completion_groups": {
            "none_complete": [{"student_id": "101"}],
            "partial_complete": [],
        }}

        with patch(
            "canvas_mcp.core.cache.resolve_numeric_course_id",
            new=AsyncMock(side_effect=[("60366", None), ("99999", None), ("60366", None)]),
        ), patch(
            "canvas_mcp.core.peer_reviews.PeerReviewAnalyzer.get_completion_analytics",
            new=AsyncMock(return_value=analytics),
        ), patch(
            "canvas_mcp.tools.messaging.make_canvas_request", new=fake_canvas_request,
        ):
            tool = get_educator_tool_function("send_peer_review_followup_campaign")
            preview = await tool("badm_350_120251", 42)
            token = preview["confirmation_token"]
            changed = await tool("badm_350_120251", 42, confirmation_token=token)
            reverted = await tool("badm_350_120251", 42, confirmation_token=token)

        assert "error" in changed
        assert changed["nothing_sent"] is True
        assert "already used" in reverted["error"]
        assert not [request for request in requests if request[0] == "post"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("identifier", ["unknown", "sis_course_id:missing", "duplicate"])
    async def test_peer_review_campaign_refuses_unresolved_course(self, identifier):
        """Unknown and ambiguous aliases must fail before analytics or messaging."""
        courses = [
            {"id": 60366, "course_code": "duplicate"},
            {"id": 99999, "course_code": "duplicate"},
        ]
        with patch(
            "canvas_mcp.core.cache.fetch_all_paginated_results",
            new=AsyncMock(return_value=courses),
        ), patch(
            "canvas_mcp.core.cache.make_canvas_request",
            new=AsyncMock(return_value={"error": "HTTP error: 404"}),
        ), patch(
            "canvas_mcp.core.peer_reviews.PeerReviewAnalyzer.get_completion_analytics",
            new=AsyncMock(return_value={"completion_groups": {
                "none_complete": [{"student_id": "101"}],
            }}),
        ) as analyze, patch(
            "canvas_mcp.tools.messaging.make_canvas_request",
            new=AsyncMock(return_value={"name": "Essay 1", "html_url": ""}),
        ) as request:
            tool = get_educator_tool_function("send_peer_review_followup_campaign")
            result = await tool(identifier, 42)

        assert "error" in result
        assert result["nothing_sent"] is True
        analyze.assert_not_awaited()
        request.assert_not_awaited()


class TestAnnouncementTools:
    """Test announcement tool functions."""

    @pytest.mark.asyncio
    async def test_list_announcements(self):
        """Test listing announcements."""
        mock_announcements = [
            {"id": 301, "title": "Important Update", "message": "Test"},
            {"id": 302, "title": "Reminder", "message": "Don't forget"}
        ]

        with patch('canvas_mcp.core.client.fetch_all_paginated_results', new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = mock_announcements

            from canvas_mcp.core.client import fetch_all_paginated_results

            result = await fetch_all_paginated_results("/courses/12345/discussion_topics", {"only_announcements": True})

            assert len(result) == 2
            assert result[0]["title"] == "Important Update"

    @pytest.mark.asyncio
    async def test_create_announcement(self):
        """Test creating an announcement."""
        announcement_data = {
            "title": "New Announcement",
            "message": "This is important"
        }

        with patch('canvas_mcp.core.client.make_canvas_request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = {"id": 303, "title": "New Announcement"}

            from canvas_mcp.core.client import make_canvas_request

            result = await make_canvas_request("post", "/courses/12345/discussion_topics", data=announcement_data)

            assert result["title"] == "New Announcement"

    @pytest.mark.asyncio
    async def test_delete_announcement(self):
        """Test deleting an announcement."""
        with patch('canvas_mcp.core.client.make_canvas_request', new_callable=AsyncMock) as mock_request:
            mock_request.return_value = {"id": 303, "deleted": True}

            from canvas_mcp.core.client import make_canvas_request

            result = await make_canvas_request("delete", "/courses/12345/discussion_topics/303")

            assert "deleted" in result or "id" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


@pytest.mark.asyncio
async def test_peer_review_post_exception_reports_uncertain_delivery_and_keeps_token():
    """A accepted POST with a malformed reply must not be described as unsent."""
    calls = []

    async def responder(method, endpoint, **kwargs):
        if endpoint.endswith('/permissions'):
            return {'manage_grades': True}
        if method == 'get':
            return {'name': 'Peer review', 'html_url': 'https://canvas.example/assignment'}
        calls.append(kwargs['data'])
        # Canvas accepted the message, but the JSON response is unexpectedly null.
        return None

    with patch('canvas_mcp.core.cache.get_course_id', new=AsyncMock(return_value='123')), \
         patch('canvas_mcp.tools.messaging.make_canvas_request', new=responder):
        tool = get_educator_tool_function('send_peer_review_inbox_messages')
        preview = await tool('123', 42, ['101'])
        token = preview['confirmation_token']
        result = await tool('123', 42, ['101'], confirmation_token=token)
        replay = await tool('123', 42, ['101'], confirmation_token=token)
    assert len(calls) == 1
    assert 'already used' in replay['error']
    assert result.get('nothing_sent') is not True
    assert result.get('delivery_uncertain') is True
    assert 'check' in result['error'].lower()


@pytest.mark.asyncio
@pytest.mark.parametrize('first_error', [False, True])
async def test_peer_review_campaign_counts_confirmed_batches_without_replay(first_error):
    import asyncio

    entered, finish = asyncio.Event(), asyncio.Event()
    calls = []
    analytics = {'completion_groups': {
        'none_complete': [{'student_id': 101}],
        'partial_complete': [{'student_id': 102}],
    }}

    async def responder(method, endpoint, **kwargs):
        if method == 'get':
            return {'name': 'Essay', 'html_url': ''}
        calls.append(kwargs['data'])
        if len(calls) == 1:
            entered.set()
            await finish.wait()
            if first_error:
                return {'error': 'HTTP error: 500'}
        return [{'id': len(calls)}]

    with patch('canvas_mcp.core.cache.resolve_numeric_course_id', new=AsyncMock(return_value=('123', None))), \
         patch('canvas_mcp.core.peer_reviews.PeerReviewAnalyzer.get_completion_analytics', new=AsyncMock(return_value=analytics)), \
         patch('canvas_mcp.tools.messaging.make_canvas_request', new=responder):
        tool = get_educator_tool_function('send_peer_review_followup_campaign')
        preview = await tool('123', 42)
        token = preview['confirmation_token']
        owner = asyncio.create_task(tool('123', 42, confirmation_token=token))
        await entered.wait()
        try:
            blocked = await tool('123', 42, confirmation_token=token)
            assert 'already used' in blocked['error']
        finally:
            finish.set()
            result = await owner
        assert 'already used' in (await tool('123', 42, confirmation_token=token))['error']
    assert [c['recipients[]'] for c in calls] == [['101'], ['102']]
    assert result['summary']['urgent_reminders_sent'] == (0 if first_error else 1)
    assert result['summary']['partial_reminders_sent'] == 1
    assert result['summary']['total_reminders_sent'] == (1 if first_error else 2)
    assert result['success'] is (not first_error)


@pytest.mark.asyncio
@pytest.mark.parametrize('error', ['HTTP error: 400', 'HTTP error: 500'])
async def test_peer_review_mismatch_burn_survives_inflight_outcome(error):
    import asyncio

    entered, finish = asyncio.Event(), asyncio.Event()
    posts = []

    async def responder(method, endpoint, **kwargs):
        if endpoint.endswith('/permissions'):
            return {'manage_grades': True}
        if method == 'get':
            return {'name': 'Essay', 'html_url': ''}
        posts.append(kwargs['data'])
        entered.set()
        await finish.wait()
        return {'error': error}

    with patch('canvas_mcp.core.cache.get_course_id', new=AsyncMock(return_value='123')), \
         patch('canvas_mcp.tools.messaging.make_canvas_request', new=responder):
        tool = get_educator_tool_function('send_peer_review_inbox_messages')
        preview = await tool('123', 42, ['101'], custom_message='approved')
        token = preview['confirmation_token']
        owner = asyncio.create_task(tool('123', 42, ['101'], custom_message='approved', confirmation_token=token))
        await entered.wait()
        try:
            mismatch = await tool('123', 42, ['102'], custom_message='changed', confirmation_token=token)
            assert 'does not match' in mismatch['error']
        finally:
            finish.set()
            await owner
        assert 'already used' in (await tool('123', 42, ['101'], custom_message='approved', confirmation_token=token))['error']
    assert len(posts) == 1
    assert posts[0]['recipients[]'] == ['101']
