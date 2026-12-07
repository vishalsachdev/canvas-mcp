"""HTTP boundary regressions; never contact a real LMS or media provider."""

import httpx
import pytest

from canvas_mcp.integrations import kaltura


@pytest.mark.parametrize(
    "url",
    [
        "http://kaf.example.edu/",
        "https://user:secret@kaf.example.edu/",
        "https://kaf.example.edu:444/",
        "https://kaf.example.edu/#secret",
    ],
)
def test_https_validation_rejects_credential_and_scheme_confusion(url):
    with pytest.raises(kaltura.KalturaIntegrationError):
        kaltura._require_https(url, what="Test URL")


@pytest.mark.parametrize("status", [302, 307, 308])
async def test_redirect_target_is_checked_before_any_request(status):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(
            status, headers={"location": "https://other.example.edu/"}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(kaltura.KalturaIntegrationError):
            await kaltura._request(
                client,
                "GET",
                "https://kaf.example.edu/start",
                allowed_origins={"https://kaf.example.edu"},
            )
    assert seen == ["https://kaf.example.edu/start"]


async def test_post_body_is_never_replayed_to_another_origin():
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(307, headers={"location": "https://canvas.example.edu/"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(kaltura.KalturaIntegrationError):
            await kaltura._request(
                client,
                "POST",
                "https://kaf.example.edu/start",
                data={"id_token": "secret"},
                allowed_origins={
                    "https://kaf.example.edu",
                    "https://canvas.example.edu",
                },
            )
    assert seen == ["https://kaf.example.edu/start"]


async def test_redirect_loop_is_bounded():
    seen = []

    def handler(request):
        seen.append(request.url)
        return httpx.Response(302, headers={"location": "/again"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(kaltura.KalturaIntegrationError):
            await kaltura._request(
                client,
                "GET",
                "https://kaf.example.edu/start",
                allowed_origins={"https://kaf.example.edu"},
            )
    assert len(seen) <= 6


async def test_large_response_is_refused(monkeypatch):
    monkeypatch.setattr(kaltura, "_MAX_RESPONSE_BYTES", 32, raising=False)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"x" * 33)
    )
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(kaltura.KalturaIntegrationError):
            await kaltura._request(
                client,
                "GET",
                "https://kaf.example.edu/start",
                allowed_origins={"https://kaf.example.edu"},
            )


async def test_missing_configuration_never_launches_canvas(monkeypatch):
    from unittest.mock import AsyncMock

    monkeypatch.setenv("KALTURA_ENABLED", "true")
    monkeypatch.delenv("KALTURA_KAF_URL", raising=False)
    launch = AsyncMock()
    monkeypatch.setattr(kaltura, "make_canvas_request", launch)
    with pytest.raises(kaltura.KalturaIntegrationError, match="KALTURA_KAF_URL"):
        await kaltura.open_media_gallery(123, external_tool_id=45)
    launch.assert_not_awaited()


def session_for(client, html=""):
    return kaltura.KalturaMediaGallerySession(
        client,
        course_id=123,
        external_tool_id=45,
        kaf_origin="https://kaf.example.edu",
        channel_url="https://kaf.example.edu/channel/course/678",
        channel_html=html,
    )


@pytest.mark.parametrize("external_segment", [False, True])
async def test_segmented_caption_fallback_checks_every_segment(external_segment):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        if "/segmentDuration/10000/" in str(request.url):
            return httpx.Response(404)
        if request.url.path.endswith("a.m3u8"):
            first = (
                "https://foreign.example.edu/leak" if external_segment else "first.vtt"
            )
            return httpx.Response(200, text=f"#EXTM3U\n{first}\nsecond.vtt\n")
        text = "One." if request.url.path.endswith("first.vtt") else "Two."
        return httpx.Response(
            200, text=f"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n{text}\n"
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        session = session_for(client)
        if external_segment:
            with pytest.raises(kaltura.KalturaIntegrationError):
                await session._fetch_vtt("1_caption1", "temporary-ks")
            assert len(seen) == 2
        else:
            vtt, fallback = await session._fetch_vtt("1_caption1", "temporary-ks")
            assert fallback is True
            assert kaltura.vtt_to_text(vtt) == "One.\nTwo."
    assert all(url.startswith("https://cfvod.kaltura.com/") for url in seen)


async def test_caption_listing_reads_later_pages():
    from urllib.parse import parse_qs

    pages = []

    def handler(request):
        form = parse_qs(request.content.decode())
        page = int(form["pager:pageIndex"][0])
        pages.append(page)
        start, stop = (0, 50) if page == 1 else (50, 51)
        return httpx.Response(
            200,
            json={
                "totalCount": 51,
                "objects": [
                    {
                        "id": f"1_caption{i}",
                        "entryId": "0_abc123",
                        "status": 2,
                        "languageCode": "en",
                    }
                    for i in range(start, stop)
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        captions = await session_for(client)._caption_assets(
            "0_abc123", ks="temporary-ks", service_url="https://www.kaltura.com/api_v3"
        )
    assert pages == [1, 2]
    assert len(captions) == 51
    assert captions[-1].asset_id == "1_caption50"


@pytest.mark.parametrize("wrong_gallery", [False, True])
async def test_gallery_pagination_keeps_course_scope_and_limit(wrong_gallery):
    def entry(entry_id, gallery="678"):
        return f'<li class="galleryItem" aria-setsize="2"><a class="item_link" href="/media/t/{entry_id}/{gallery}">Lecture</a></li>'

    first = (
        entry("1_first")
        + '<script>startEndlessScroller("channelGallery", "/gallery-page");</script>'
    )
    seen = []

    def handler(request):
        seen.append(str(request.url))
        assert request.url.params["page"] == "2"
        return httpx.Response(
            200,
            json={
                "content": [
                    {"content": entry("0_second", "999" if wrong_gallery else "678")}
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        session = session_for(client, first)
        if wrong_gallery:
            with pytest.raises(
                kaltura.KalturaIntegrationError, match="different gallery"
            ):
                await session.list_entries(max_entries=2)
        else:
            entries, count = await session.list_entries(max_entries=2)
            assert [e.entry_id for e in entries] == ["1_first", "0_second"]
            assert count == 2
    assert len(seen) == 1


@pytest.mark.parametrize(
    ("first_cue_end", "expected_text", "expected_requests"),
    [
        # Ends well inside the first 10,000 second window: one request.
        ("00:50:00.000", "One.", 1),
        # Ends at the edge of the window: the next window is read too.
        ("02:46:35.000", "One.\nTwo.", 2),
    ],
)
async def test_direct_caption_download_reads_past_the_first_window(
    first_cue_end, expected_text, expected_requests
):
    seen = []

    def handler(request):
        url = str(request.url)
        seen.append(url)
        assert "/segmentDuration/10000/" in url
        if url.endswith("/segmentIndex/1.vtt"):
            return httpx.Response(
                200, text=f"WEBVTT\n\n00:00:01.000 --> {first_cue_end}\nOne.\n"
            )
        if url.endswith("/segmentIndex/2.vtt"):
            return httpx.Response(
                200, text="WEBVTT\n\n02:47:00.000 --> 02:47:05.000\nTwo.\n"
            )
        raise AssertionError(f"unexpected request: {url}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        vtt, fallback = await session_for(client)._fetch_vtt(
            "1_caption1", "temporary-ks"
        )

    assert fallback is False
    assert kaltura.vtt_to_text(vtt) == expected_text
    assert len(seen) == expected_requests


async def test_gallery_pagination_keeps_the_scroller_url_query():
    """The scroller URL's own query selects the gallery; page fields are added to it."""
    first = (
        '<li class="galleryItem" aria-setsize="2">'
        '<a class="item_link" href="/media/t/1_first/678">Lecture</a></li>'
        '<script>startEndlessScroller("channelGallery", '
        '"/gallery-page?channelId=678&amp;sort=recent&amp;page=9");</script>'
    )
    seen = []

    def handler(request):
        seen.append(request.url)
        return httpx.Response(
            200,
            json={
                "content": [
                    {
                        "content": '<li class="galleryItem" aria-setsize="2">'
                        '<a class="item_link" href="/media/t/0_second/678">Lecture</a></li>'
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        entries, _ = await session_for(client, first).list_entries(max_entries=2)

    assert [e.entry_id for e in entries] == ["1_first", "0_second"]
    assert len(seen) == 1
    assert seen[0].path == "/gallery-page"
    assert sorted(seen[0].params.multi_items()) == [
        ("channelId", "678"),
        ("format", "ajax"),
        ("page", "2"),
        ("sort", "recent"),
    ]


def test_missing_captions_are_an_error_not_an_empty_transcript():
    with pytest.raises(kaltura.KalturaIntegrationError, match="No ready caption"):
        kaltura._choose_caption([], "en")


async def test_cancelled_launch_closes_its_temporary_client(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock

    monkeypatch.setenv("KALTURA_ENABLED", "true")
    monkeypatch.setenv("KALTURA_KAF_URL", "https://kaf.example.edu")
    monkeypatch.setenv("CANVAS_API_URL", "https://canvas.example.edu/api/v1")
    monkeypatch.setattr(
        kaltura,
        "make_canvas_request",
        AsyncMock(
            return_value={
                "url": "https://canvas.example.edu/launch?session_token=temporary"
            }
        ),
    )
    client = httpx.AsyncClient()
    monkeypatch.setattr(kaltura.httpx, "AsyncClient", lambda **kwargs: client)
    monkeypatch.setattr(
        kaltura, "_request", AsyncMock(side_effect=asyncio.CancelledError)
    )
    with pytest.raises(asyncio.CancelledError):
        await kaltura.open_media_gallery(123, external_tool_id=45)
    assert client.is_closed


async def test_no_tool_id_never_uses_a_campus_default(monkeypatch):
    from unittest.mock import AsyncMock

    monkeypatch.setenv("KALTURA_ENABLED", "true")
    monkeypatch.setenv("KALTURA_KAF_URL", "https://kaf.example.edu")
    monkeypatch.delenv("KALTURA_EXTERNAL_TOOL_ID", raising=False)
    monkeypatch.setenv("CANVAS_API_URL", "https://canvas.example.edu/api/v1")
    launch = AsyncMock()
    monkeypatch.setattr(kaltura, "make_canvas_request", launch)
    with pytest.raises(kaltura.KalturaIntegrationError, match="external_tool_id"):
        await kaltura.open_media_gallery(123)
    launch.assert_not_awaited()


async def test_network_error_does_not_expose_signed_url():
    def handler(request):
        raise httpx.ConnectError(
            "failed URL includes secret-playback-ks", request=request
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(kaltura.KalturaIntegrationError) as error:
            await kaltura._request(
                client,
                "GET",
                "https://kaf.example.edu/start?ks=secret-playback-ks",
                allowed_origins={"https://kaf.example.edu"},
            )
    assert "secret-playback-ks" not in str(error.value)
    assert error.value.__suppress_context__ is True
